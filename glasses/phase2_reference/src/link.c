#include "field_guard.h"
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/gatt.h>
#include <psa/crypto.h>
#include <string.h>
#include "link.h"
#include "display_hal.h"

#define SERVICE BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0x329cec83,0x4664,0x4f97,0xb130,0xcf008cedce62))
#define SNAP BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0x60c1ecc4,0xc62b,0x41ef,0x8d57,0x77d044e0caf2))
#define RECEIPT BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0xbe55946f,0xbc1c,0x4098,0x9618,0x1665ccd51e84))
#define MOUNT BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0x3309aa93,0x8549,0x4500,0x9eb8,0x90700ac78891))
#define MAC PSA_ALG_HMAC(PSA_ALG_SHA_256)
static psa_key_id_t credential;
static int64_t offset;
static rv_receiver_t receiver;
static atomic_t armed, status_pending;
static uint64_t status_stamp;
static unsigned status_code;
static bool (*withdraw)(void);
static struct k_spinlock guard;
static uint64_t epoch(void) {
    return k_ticks_to_us_floor64(k_uptime_ticks()) + offset;
}
__weak int rv_load_pairing(uint32_t *id, uint8_t key[32], int64_t *offset_us) {
    ARG_UNUSED(id); ARG_UNUSED(key); ARG_UNUSED(offset_us);
    return -EACCES;
}
static bool blank(void) {
    atomic_clear(&status_pending);
    atomic_clear(&armed);
    return withdraw && withdraw();
}
static void receipt(struct bt_conn *conn, const roadvision_hazard_packet_t *p);
static ssize_t write_snapshot(struct bt_conn *conn, const struct bt_gatt_attr *attr,
    const void *data, uint16_t len, uint16_t off, uint8_t flags) {
    ARG_UNUSED(attr);
    static const char prefix[] = "RoadVision/ICD07/v2";
    uint8_t msg[sizeof(prefix)-1+RV_PACKET_SIZE];
    if (off || flags || len != RV_PACKET_SIZE+32) {
        blank();
        return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
    }
    memcpy(msg, prefix, sizeof(prefix)-1);
    memcpy(msg+sizeof(prefix)-1, data, RV_PACKET_SIZE);
    if (psa_mac_verify(credential, MAC, msg, sizeof(msg),
                       (const uint8_t *)data + RV_PACKET_SIZE, 32) != PSA_SUCCESS) {
        blank();
        return BT_GATT_ERR(BT_ATT_ERR_AUTHENTICATION);
    }
    k_spinlock_key_t key = k_spin_lock(&guard);
    bool ok = rv_receive(&receiver, data, RV_PACKET_SIZE, epoch(), receiver.session_id);
    roadvision_hazard_packet_t accepted = receiver.latest;
    atomic_clear(&status_pending);
    atomic_set(&armed, ok);
    k_spin_unlock(&guard, key);
    if (!ok || !rv_link_mask()) {
        if (blank() && ok && !rv_threat_count(&accepted)) {
            if (rv_packet_state(&accepted)==RV_CRITICAL_FAULT) receipt(conn, &accepted);
            if (rv_packet_state(&accepted)==RV_RADAR_BLOCKED) atomic_set(&status_pending,1);
        }
    }
    return ok ? len : BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
}
/* Optional maintenance channel. Cannot refresh the receiver watchdog or
 * authorize any threat. Status and snapshot share an authenticated epoch. */
static ssize_t write_mount(struct bt_conn *conn, const struct bt_gatt_attr *attr,
    const void *data, uint16_t len, uint16_t off, uint8_t flags) {
    ARG_UNUSED(conn); ARG_UNUSED(attr);
    static const char prefix[]="RoadVision/ICD07/v2D5";
    const uint8_t *bytes=data;
    uint8_t msg[sizeof(prefix)-1+13];
    if (off || flags || len != 13+32) return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
    memcpy(msg,prefix,sizeof(prefix)-1);
    memcpy(msg+sizeof(prefix)-1,bytes,13);
    if (psa_mac_verify(credential,MAC,msg,sizeof(msg),bytes+13,32)!=PSA_SUCCESS)
        return BT_GATT_ERR(BT_ATT_ERR_AUTHENTICATION);
    uint64_t stamp=rv_get_le(bytes+4,8);
    k_spinlock_key_t key=k_spin_lock(&guard);
    bool ok=atomic_cas(&status_pending,1,0) && stamp>status_stamp && receiver.session_id==rv_get_le(bytes,4) &&
        rv_maintenance_mask(&receiver,epoch(),stamp,bytes[12]);
    if (ok) {
        status_stamp=stamp;
        status_code=bytes[12];
        atomic_set(&armed,1);
    }
    k_spin_unlock(&guard,key);
    return ok ? len : BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
}
BT_GATT_SERVICE_DEFINE(rv_service,
    BT_GATT_PRIMARY_SERVICE(SERVICE),
    BT_GATT_CHARACTERISTIC(SNAP, BT_GATT_CHRC_WRITE, BT_GATT_PERM_WRITE, NULL, write_snapshot, NULL),
    BT_GATT_CHARACTERISTIC(RECEIPT, BT_GATT_CHRC_NOTIFY, BT_GATT_PERM_NONE, NULL, NULL, NULL),
    BT_GATT_CCC(NULL, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
    BT_GATT_CHARACTERISTIC(MOUNT, BT_GATT_CHRC_WRITE, BT_GATT_PERM_WRITE, NULL, write_mount, NULL)
);
/* Only attest an accepted blank request and deasserted enable pin, never optical extinction. */
static void receipt(struct bt_conn *conn, const roadvision_hazard_packet_t *p) {
    const struct bt_gatt_attr *attr=&rv_service.attrs[4];
    if (!bt_gatt_is_subscribed(conn,attr,BT_GATT_CCC_NOTIFY)) return;
    static const char domain[]="RoadVision/ICD07/v2blank-buffer";
    uint8_t msg[sizeof(domain)-1+12], tag[32];
    size_t n=0;
    memcpy(msg,domain,sizeof(domain)-1);
    memcpy(msg+sizeof(domain)-1,p->seq_le,4);
    memcpy(msg+sizeof(domain)-1+4,p->tx_us_le,8);
    if (psa_mac_compute(credential,MAC,msg,sizeof(msg),tag,sizeof(tag),&n)==PSA_SUCCESS &&
        n==sizeof(tag)) (void)bt_gatt_notify(conn,attr,tag,n);
}
static void disconnected(struct bt_conn *c, uint8_t reason) {
    ARG_UNUSED(c); ARG_UNUSED(reason);
    blank(); /* Re-provision a new session before advertising again. */
}
BT_CONN_CB_DEFINE(callbacks) = { .disconnected = disconnected };
unsigned rv_link_mask(void) {
    k_spinlock_key_t key = k_spin_lock(&guard);
    uint64_t now=epoch();
    unsigned mask = atomic_get(&armed) ? rv_alert_mask(&receiver, now) : 0;
    if (!mask && atomic_get(&armed) && status_stamp)
        mask=rv_maintenance_mask(&receiver,now,status_stamp,status_code);
    k_spin_unlock(&guard, key);
    return mask;
}
int rv_link_start(bool (*cut)(void)) {
    if (!rv_channel(0,0,true)) return -EACCES;
    uint8_t key[32] = {0};
    uint32_t id = 0;
    withdraw = cut;
    if (rv_load_pairing(&id, key, &offset) || !rv_bind_session(&receiver, id))
        return -EACCES;
    psa_key_attributes_t attr = PSA_KEY_ATTRIBUTES_INIT;
    psa_set_key_type(&attr, PSA_KEY_TYPE_HMAC);
    psa_set_key_usage_flags(&attr, PSA_KEY_USAGE_VERIFY_MESSAGE|PSA_KEY_USAGE_SIGN_MESSAGE);
    psa_set_key_algorithm(&attr, MAC);
    bool ok = psa_crypto_init() == PSA_SUCCESS &&
        psa_import_key(&attr, key, sizeof(key), &credential) == PSA_SUCCESS;
    for (size_t i=0; i<sizeof(key); ++i) ((volatile uint8_t *)key)[i] = 0;
    if (!ok || bt_enable(NULL)) return -EIO;
    const struct bt_data ad[] = {
        BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
        BT_DATA(BT_DATA_NAME_COMPLETE, CONFIG_BT_DEVICE_NAME, sizeof(CONFIG_BT_DEVICE_NAME)-1)
    };
    return bt_le_adv_start(BT_LE_ADV_CONN_FAST_1, ad, ARRAY_SIZE(ad), NULL, 0);
}

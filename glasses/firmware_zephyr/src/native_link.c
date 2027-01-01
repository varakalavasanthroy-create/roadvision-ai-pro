/* native_sim only. No hardware UART, GPIO or BLE access. */
#include <nsi_main.h>
#include <zephyr/version.h>
#include <stdio.h>

int rv_native_replay(int argc, char **argv);

int main(void) {
    char *args[] = {"hil_bridge", "--hud", NULL};
    printf("RV-LINK %s\n", KERNEL_VERSION_STRING);
    fflush(stdout);
    nsi_exit(rv_native_replay(2, args));
    return 0;
}

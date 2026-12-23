"""No CARLA import, discovery, network connection or asset acquisition."""


class OfflineCarla:
    enabled = False

    def connect(self) -> None:
        raise RuntimeError("CARLA disabled. Only local trace replay is available.")

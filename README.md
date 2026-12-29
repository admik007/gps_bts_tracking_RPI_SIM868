# GPS + BTS Tracking

Combined firmware repository for the SIM868 GPS/BTS tracking system. The original GPS and BTS repositories remain unchanged.

## Firmware layout

```text
firmware/
├── main.py                 # shared bootloader and OTA updater
├── config.py.example       # copy to config.py on each Pico
├── sender/
│   ├── app.py
│   ├── sim868.py
│   └── manifest.json
└── receiver/
    ├── app.py
    ├── modem.py
    ├── mqtt.py
    ├── gps.py
    ├── lcd.py
    ├── bts_receiver.py
    ├── bts_flash_queue.py
    ├── flash_logger.py
    ├── logger.py
    ├── sdcard.py
    ├── trackpoint.py
    └── manifest.json
```

The root `main.py` and device-local `config.py` are shared. Set `DEVICE_ROLE = "sender"` on the three remote BTS Pico nodes, and `DEVICE_ROLE = "receiver"` on the central Telekom Pico.

## OTA and Nginx

Nginx already routes requests by Pico `device_id`:

- Sender device IDs are routed to `/opt/gps_bts_tracking_RPI_SIM868/firmware/sender/`.
- The receiver device ID is routed to `/opt/gps_bts_tracking_RPI_SIM868/firmware/receiver/`.

The Pico requests the same URL shape for every device:

`/firmware/<device_id>/manifest.json`

The shared bootloader downloads files from that routed directory and installs them into the local role directory (`sender/` or `receiver/`). The role directory is added to MicroPython's import path before loading its `app.py`.

Each role has its own `manifest.json`. Both manifests intentionally have empty file lists until the reorganized firmware has been validated and SHA-256 hashes have been generated. The first installation must therefore be manual. The bootloader and local `config.py` are never overwritten by OTA.

## Receiver architecture

- SIM868 provides mobile data, MQTT transport and GNSS.
- Pico W creates the open Wi-Fi AP `BTS-TRACKING`.
- TCP JSONL receiver listens on `192.168.4.1:5000`.
- Existing sender protocol remains JSON + newline and `OK\\n` acknowledgement.
- Sender GPS fields are replaced with the receiver's current GPS state.
- BTS MQTT topic remains `bts/<device>/location`.
- BTS publishing uses QoS 1; TCP acknowledgement is sent after PUBACK or durable offline queue storage.
- Offline queue is limited to 512 KiB and stores only changes to the composite MCC/MNC/LAC/CellID identity.

## Sender architecture

Sender firmware reads serving-cell information and GNSS from SIM868, connects to the receiver's open Wi-Fi AP, and transmits JSONL records over TCP port 5000.

## Initial integration status

This is an initial integration build and has not yet been validated on hardware. Do not populate OTA manifests until both roles have been tested on the Pico W hardware.

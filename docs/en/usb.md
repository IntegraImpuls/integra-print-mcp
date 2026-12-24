# USB printer

`tsclp` opens the usblp character device, usually `/dev/usb/lp*`. It does not open `/dev/bus/usb` and it does not use libusb.

Confirm the node with `ls -l /dev/usb/lp*`. Give the CUPS backend access to that node. Do not make the node world-writable.

Unplug a different printer only if you know which cable it is. The backend will not invent a device path.

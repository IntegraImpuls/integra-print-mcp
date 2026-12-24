# LXC

An unprivileged container can run the file transport with no printer. USB printing needs a deliberate device passthrough of the usblp node, arranged by the host administrator. Do not mount the host `/dev` tree.

Copy the units into the container. Do not share the container's data directory with another tenant.

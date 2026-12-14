# Pico USB roles and identity

Console is interface 0, Reserved is interface 2 (with data interface 3), Management is interface 4, and Logging is interface 6. Application images drain its input with bounded servicing and provide no parser, response, or execution entry. The optional RFBench diagnostic image alone retains its independent, diagnostic Commands interface at that allocation.

Discover Management directly, using the advertised USB role. Validate the physical USB parent, serial, VID/PID, role, full device identity, and boot/session binding. Existing explicit interface-2 locators may resolve interface 4 only under the same verified parent and identity. Ambiguous or missing roles refuse. Never probe Console or infer identity from tty numbering. USB permissions and physical access remain the host authority boundary.

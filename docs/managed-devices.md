# Fleet target management

Fleet retains saved connection profiles, USB and DNS-SD discovery, duplicate-name identity labels, target management, native scheduling, status, pairing, and recovery. Saving or viewing a profile neither selects an output nor enables recurrence. Per-target drafts and accepted-write recovery remain bound to full device, boot, profile generation, and revision.


Use explicit status and native stop controls for the selected Pico. Unknown replies retain the hold and draft, and require authoritative readback. A different target remains independently manageable. Local Pi Operations continues to control the Pi’s own native execution.

## Selected Pico Si5351 reference

In the selected Pico’s radio settings, choose the module’s 25 or 27 MHz reference frequency and its wiring. The tested QRP Labs Rev. 6 uses a 25 MHz active TCXO driving XA. A passive crystal across XA/XB requires the module’s specified 6, 8, or 10 pF internal load. Selecting external XA clears the load. Standard firmware uses GP4/GP5 for I²C, CLK0 for transmit, and optional CLK2 feedback to GP7. Save, restart the Pico, rediscover it, and compare the boot reference with the saved reference. Existing schedules and time permissions still govern transmission.

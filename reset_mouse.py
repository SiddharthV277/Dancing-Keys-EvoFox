"""
Reset EvoFox mouse to factory default state.
Sends the DPI 1 (Blue) profile command, then turns lighting ON,
so the physical DPI buttons work normally again.
"""
import pywinusb.hid as hid
import time
import sys

MOUSE_VID = 0x18F8
MOUSE_PID = 0x1286

# DPI 1 = Blue (the default power-on state)
CMD_DPI1_BLUE = [0x07, 0x09, 0x00, 0xcb, 0x0f, 0x00, 0x00, 0x00]
CMD_LIGHT_ON  = [0x07, 0x13, 0x7f, 0x13, 0x0f, 0x00, 0x00, 0x00]

def main():
    print("Resetting EvoFox mouse to default state...")
    
    filt = hid.HidDeviceFilter(vendor_id=MOUSE_VID, product_id=MOUSE_PID)
    devices = filt.get_devices()
    
    target = None
    for d in devices:
        try:
            d.open()
            for r in d.find_feature_reports():
                if r.report_id == 0x07:
                    target = d
                    report = r
                    break
            if target:
                break
            d.close()
        except:
            pass
    
    if not target:
        print("Mouse not found!")
        sys.exit(1)
    
    # Step 1: Set DPI profile back to Blue (DPI 1)
    print("  Setting DPI to profile 1 (Blue)...")
    report.set_raw_data(CMD_DPI1_BLUE)
    report.send()
    time.sleep(0.1)
    
    # Step 2: Turn lighting effect ON
    print("  Turning lighting ON...")
    report.set_raw_data(CMD_LIGHT_ON)
    report.send()
    time.sleep(0.1)
    
    # Step 3: Close the device cleanly so hardware buttons take back control
    target.close()
    print("Done! DPI buttons should work normally now.")
    print("Try pressing the DPI +/- buttons on the mouse.")

if __name__ == "__main__":
    main()

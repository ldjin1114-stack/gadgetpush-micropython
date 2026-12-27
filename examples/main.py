# main.py stays on the board. It joins the Wi-Fi and starts the newest version of app.py.
import gadgetpush

gadgetpush.wifi("your-wifi", "your-wifi-password")
gadgetpush.start("YOUR_DEVICE_KEY")

import requests
import random

USERNAMES = ["vanlex", "ondsve", "dember", "vanlow", "vandor", "debnie", "dekwar", "willod", "vanbar", "juan", "vanwim", "naemat"]
APPS_NAMES = ["WHAT", "Serial", "JTAG", "Touchscreen", "SRAM", "Ethernet", "DriveDoctor", "Profibus", "SACOffline"]

BASE_URL = "http://localhost:8000/api/WHAT_tools_action"

for username in USERNAMES:
    for app_name in APPS_NAMES:
        for _ in range(random.randint(0, 10)):
            url = f"{BASE_URL}/{username}_{app_name}"
            try:
                response = requests.get(url, timeout=5)
                print(url, response.status_code)
            except requests.RequestException as e:
                print(url, "ERROR", e)
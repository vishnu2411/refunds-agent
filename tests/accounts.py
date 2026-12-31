"""Public, fictional credentials shared by HTTP tests and offline evaluation."""

import re

ACCOUNTS = {
    "CU-1": ("meera@example.com", "Linen!204"),
    "CU-2": ("karthik@example.com", "Brass!318"),
    "CU-3": ("shabnam@example.com", "Oak!562"),
    "CU-4": ("daniel@example.com", "Mirror!741"),
}


def csrf(client):
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/").text)[1]


def login(client, owner):
    email, password = ACCOUNTS[owner]
    response = client.post(
        "/login", data={"csrf": csrf(client), "email": email, "password": password}
    )
    if response.status_code != 303:
        raise RuntimeError("Demo login failed")

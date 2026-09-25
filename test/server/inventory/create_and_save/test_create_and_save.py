import os
import sys
sys.path.insert(1, os.path.join(sys.path[0], "../../../..")) # To get KitchenInventory

from fastapi.testclient import TestClient


from KitchenInventory.server import app
import KitchenInventory as kit

client = TestClient(app)
#     class TestCreate:


#         def test_single(self):
#             name = "inv"
#             response = client.put(f"/inventory/create?name={name}")
#             assert response.status_code == 200
#             assert response.json() == {"msg": f"Created Inventory '{name}'"}

CURR_DIR = os.getcwd()

try:
    os.remove(f"{CURR_DIR}/inventories/custom_name.csv")
except OSError:
    pass

try:
    os.remove(f"{CURR_DIR}/inventories/new_name_saved.csv")
except OSError:
    pass








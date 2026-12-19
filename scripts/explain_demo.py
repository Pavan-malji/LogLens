from api.explainer import explain

print(explain([
    {"template": "Payment <*> completed in <*>ms", "count": 35, "mean": 59.9, "z": -3.1},
    {"template": "Order <*> created for user <*>", "count": 35, "mean": 53.3, "z": -2.3},
    {"template": "User <*> logged in from <*>", "count": 43, "mean": 61.6, "z": -2.1},
]))
from urllib.parse import urlencode

params = {
    "name": "John Doe",
    "age": 30,
    "city": "New York"
}
encoded_params = urlencode(params)
print(f"Encoded parameters: {encoded_params}")
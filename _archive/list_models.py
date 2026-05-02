from google import genai

# Use your actual key here
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')
client = genai.Client(api_key=GEMINI_API_KEY)

print("Fetching models available for your key...")
try:
    for model in client.models.list():
        print(f"-> {model.name}")
except Exception as e:
    print(f"Error: {e}")
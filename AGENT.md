# Development Environment

**Dependency Management with uv**: use `uv sync` to install dependencies and `uv run` to execute *all* Python commands in the virtual environment

## Local Testing

`scripts/run_test_server.sh` can be used to run a Django server locally for testing. It will create a virtual environment, install dependencies, and start the server.

The server will be running locally at 127.0.0.1:8000. You can use `curl` command to issue GET and POST requests to test the server functionality. You can review the server log at src/django.log to find any errors. Before you issue another request, you can use `> src/django.log` command to truncate the log.

## Testing with Podman

```
podman build -t funhanzi .
podman run -p 8000:8000 --env-file ./.env funhanzi
```

# Development Best Practices

## Gemini API Usage

When interacting with the Gemini API, please use the `google.genai` library. This is the preferred and modern library for this project. The older `google.generativeai` library is deprecated and should not be used.

### Example

Here is an example of the correct way to use the `google.genai` library in this project:

```python
from google import genai

# Get the client
client = genai.Client()

# Generate content
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents="Translate the following Chinese words to English: '你好世界'.",
)

print(response.text)
```

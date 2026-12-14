# Wagtail autosave race reproduction

There is currently a race window while autosave is firing against the create page route, where a user can submit a "Save Draft" during an autosave and get a validation error.
This can be triggered manually by hitting the "Save Draft" button while the autosave spinner is visible in the top right, and is most obvious when the autosave is slow (e.g. on a slow network connection, lots of page validation).

The root cause is that the autosave does not disable the "Save Draft" button, and the `AutosaveController` does not update the url or form action until after the autosave has completed. This leads to a window where a user is able to send a conflicting create request to the server.

## Setup

Create the environment with

```
docker compose up -d
docker compose exec app /venv/bin/python manage.py migrate
docker compose exec app /venv/bin/python manage.py load_initial_data
```

Install dependencies locally

```
uv init
uv pip install -r requirements.txt
```

## Reproduction

### Manual

The timing is fairly tight on the base demo, but can still be done manually

1. Log in to the admin
2. Go to the page create form from the home page
3. Fill in a value in the title, and then immediately hit "Save Draft" while the autosave spinner is visible in the top right

### Automated

There is a playwright script that shows the race, both by holding the autosave and by slowing down the network. Run it with

```
export DATABASE_URL=postgres://app_user:changeme@127.0.0.1:5432/app_db \
export DJANGO_SETTINGS_MODULE=bakerydemo.settings.test
uv run pytest tests --tracing retain-on-failure
```

## Fixes

There are a few ways to fix this

### Frontend

1. Hold the submit event until after a pending autosave has settled. This means that the "Save Draft" button can then either resubmit a failed create, or then be routed to the edit view of the newly created page.
2. Disable the "Save Draft" button while an autosave is in flight.

### Backend

1. Add an extra token in the create form that can be used to detect a double submit and redirect or replay a request.

# Software Engineering — Practical Works

**PW1–PW8 | CineFilm**

This README documents our practical works for the Software Engineering course. We used CineFilm, a Python/Flask web application, to practice version control, testing, CI/CD, containerization, deployment and monitoring.

- Repository: [CineFilm](https://github.com/fidashka07/cinefilm)
- Deployment: [Render](https://cinefilm-c1ec.onrender.com)

## Contents

1. PW1 — Git and Version Control
2. PW2 — Building a Web Application
3. PW3 — Automated Testing
4. PW4 — Continuous Integration
5. PW5 — Containerization
6. PW6 — Continuous Delivery
7. PW7 — Deployment and Auto-Deploy
8. PW8 — Monitoring and Rollback

---

## PW1 — Git and Version Control

The first practical introduced us to Git and GitHub. We learned how to keep track of changes and work on the same project without losing previous versions of our code.

**Work completed:**

- Worked with the CineFilm repository on GitHub.
- Used commits to organize changes to our project.
- Used branches and pull requests to develop and integrate changes.
- Learned how to push and pull changes between a local and remote repository.

We covered commands such as `git init`, `git status`, `git add`, `git commit`, `git push`, `git pull` and `git checkout`.

**Result:** Git makes teamwork easier because we can work on separate branches and review changes before merging them into `main`.

---

## PW2 — Building a Web Application

For PW2, we followed the Python/Flask version of the practical instead of the JavaScript alternative.

We learned how to set up a Python environment, install Flask, manage dependencies and create routes. In CineFilm, the application is organized using an application factory and Flask Blueprints.

**Implementation:**

- `requirements.txt` contains the Python dependencies.
- `.gitignore` excludes virtual environments and secret configuration files.
- `src/__init__.py` contains the application factory.
- `run.py` starts the application.
- `src/templates/` and `src/static/` contain the frontend files.

The homepage route `/` uses `render_template("index.html")` to display the website.

The dynamic greeting route covered in the practical is also present in the current project and was used again during PW7.

The application can be started with `python run.py`.

Local address: `http://localhost:5000`

**Result:** How Flask handles requests, how routes work and how the backend connects to HTML pages.

---

## PW3 — Automated Testing

In this practical, we learned to use pytest to check whether our Flask application behaves correctly. Instead of opening every page manually, we can send requests using Flask's test client and check the responses.

Our current `tests/test_app.py` includes tests for:

| Test | Expected result |
|---|---|
| Homepage `/` | HTTP 200 and CineFilm HTML content |
| `/greet/TestUser` | `Hello, TestUser!` |
| `/greet/Fidan` | `Hello, Fidan!` |
| Unknown route | HTTP 404 |

For example, `test_greet_route` sends a request to `/greet/TestUser` and checks that the status is 200 and the response is "Hello, TestUser!".

Our project also contains tests for authentication, movie services, profiles, comments, messaging and other features.

The tests can be run using `pytest` or `pytest -v` for more detailed output.

**Result:** Automated tests help us notice when a new change breaks an existing feature.

---

## PW4 — Continuous Integration

After adding tests, we wanted GitHub to run them automatically. For this reason, we added a CI workflow using GitHub Actions.

**Our workflow:** `.github/workflows/ci.yml`

| Step | Action |
|---|---|
| 1 | Check out the repository |
| 2 | Set up Python 3.12 |
| 3 | Install dependencies from `requirements.txt` |
| 4 | Run pytest |

The workflow runs on pushes to `main` and pull requests targeting `main`.

We later verified successful CI checks during our PW7 pull requests.

**Result:** Continuous Integration helps us check code changes automatically before integrating them into the project.

---

## PW5 — Containerization

In PW5, we worked with Docker to package CineFilm and its dependencies into an image. This helps the application run in a consistent environment on different machines.

Our `Dockerfile` uses `python:3.12-slim`, installs the dependencies, copies the project files and exposes port 5000. It starts the application with `python run.py`.

To build the image locally, we can use `docker build -t cinefilm .` and run it with `docker run -p 5000:5000 --env-file .env cinefilm`.

**Result:** A Docker image is the packaged application, while a container is a running instance of that image. We later used Docker for our deployment on Render.

---

## PW6 — Continuous Delivery

In PW6, we added another GitHub Actions workflow to automatically build and publish the Docker image to GitHub Container Registry (GHCR).

**Our workflow:** `.github/workflows/cd.yml`

When a commit is pushed to `main`, the workflow checks out the repository, authenticates to GHCR using `GITHUB_TOKEN`, builds the image and publishes it with two tags:

- `ghcr.io/fidashka07/cinefilm:latest`
- `ghcr.io/fidashka07/cinefilm:<commit-sha>`

The `latest` tag points to the latest published build, while the commit SHA identifies a specific version of the code.

**Result:** CI is mainly about checking the code, while our CD workflow prepares a packaged version of the application for deployment.

---

## PW7 — Deployment and Auto-Deploy

The goal of this practical was to deploy CineFilm online and check that new changes could be deployed automatically.

We connected our GitHub repository to Render, selected the Docker environment and enabled Auto-Deploy.

### Test 1 — Dynamic greeting route

We used the branch `pw7-auto-deploy-demo` to update the `/greet/<name>` route so that it returns a personalized greeting.

We opened pull request #9, waited for the checks to pass and merged it into `main`. Render deployed the change, and we opened the following URL:

[https://cinefilm-c1ec.onrender.com/greet/Nuray](https://cinefilm-c1ec.onrender.com/greet/Nuray)

The response was **Hello, Nuray!**.

### Test 2 — Visible homepage update

We also created the branch `pw7-visible-update` and changed the homepage text in `src/templates/index.html` to **YOUR PERSONAL CINEMA UNIVERSE · LIVE ON RENDER**.

After merging pull request #10, we checked the new Render deployment and saw the updated text on the live homepage.

| Deployment test | Commit | Result at the time of testing |
|---|---|---|
| Greeting route | `b88383a` | Successful |
| Homepage update | `a455926` | Successful |

**Result:** We do not need to manually upload the project every time we make a change. Render can detect commits to the connected branch and deploy the new version automatically.

---

## PW8 — Monitoring and Rollback

After deploying CineFilm, we learned how to monitor the application and recover from deployment problems.

### 01 — Checking the logs

While checking the Render logs, we found an HTTP 500 error: *RuntimeError: A secret key is required to use CSRF.*

The problem was a missing `SECRET_KEY`. We added it to the environment variables in Render, saved the changes and checked that the homepage opened again.

The secret value is not shown in this documentation. It should be kept private.

### 02 — Monitoring with UptimeRobot

We created an HTTP(s) monitor called **CineFilm Website**, using our live website URL and a five-minute check interval.

| Dashboard reading | Observed value |
|---|---|
| Status | Up |
| Uptime | 100% |
| Incidents | 0 |
| Average response time | 165 ms |

These were the readings when we checked the newly configured monitor, not long-term uptime measurements.

### 03 — Rollback

We opened the Events page in Render and selected the earlier deployment associated with commit `b88383a`. After confirming the rollback, Render reported the deployment as successful and live.

| Rollback detail | Result |
|---|---|
| Target commit | `b88383a` |
| Status | Deploy succeeded / Live |
| Duration | 15.6 seconds |

### 04 — Re-enabling Auto-Deploy

Render disabled Auto-Deploy during the rollback. We opened the service settings and enabled it again by selecting **On Commit**.

The rollback targeted the earlier version, so the PW7 homepage update may no longer be visible. The homepage was not checked again after the rollback.

**Result:** Deploying a website is not the final step. We also need to check logs, monitor availability and know how to recover if something goes wrong.

---

## Conclusion

Through these practical works, we learned how to manage a project with Git, test a Flask application, automate testing and Docker builds, deploy the application on Render and monitor its availability. We also practiced identifying a configuration error and rolling back a deployment.

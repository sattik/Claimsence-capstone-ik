FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The code resolves "Milestone Week 2" relative to "Milestone Week 3", so keep the folder names.
COPY ["Milestone Week 2/", "Milestone Week 2/"]
COPY ["Milestone Week 3/", "Milestone Week 3/"]
COPY ["Milestone Week 4/", "Milestone Week 4/"]

RUN useradd --create-home app && chown -R app /app
USER app
WORKDIR "/app/Milestone Week 3"

# Default: the offline tests. Override the command to run the live evaluation.
CMD ["python", "test_pipeline.py"]

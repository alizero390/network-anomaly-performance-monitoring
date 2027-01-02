# Reproducible research environment for the paper's experiments.
#
#   docker build -t nadmon .
#   docker run --rm nadmon                       # runs the test suite
#   docker run --rm -v /path/to/data:/data \
#     -e NADMON_DATA_DIR="/data/UNSW-NB15" \
#     -e NADMON_CICIDS2017_DIR="/data/CICIDS2017" \
#     -e NADMON_LUFLOW_DIR="/data/LUFlow" \
#     nadmon python scripts/run_significance.py   # any script; see REPRODUCE.md
#
# The raw datasets are not in the image (licences and size); mount them at run time.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/work/src
WORKDIR /work

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .
CMD ["python", "-m", "pytest", "-q"]

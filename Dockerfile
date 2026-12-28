FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=7860
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py app_operational.py app_refinement.py LICENSE ./
COPY second_brain/ ./second_brain/
COPY data/ ./data/
COPY static/ ./static/
# These existing public routes expose retained records, not training inputs.
COPY train/training_receipt.json train/eval_report.json ./train/
EXPOSE 7860
CMD ["uvicorn", "app_refinement:app", "--host", "0.0.0.0", "--port", "7860"]

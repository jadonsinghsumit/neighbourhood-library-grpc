FROM python:3.14-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies (includes grpcio-tools for proto code generation)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the proto definition and generate gRPC stubs inside the image
COPY proto/ ./proto/
RUN mkdir -p app/grpc_generated && \
    python -m grpc_tools.protoc \
        --proto_path=proto \
        --python_out=app/grpc_generated \
        --grpc_python_out=app/grpc_generated \
        library.proto && \
    sed -i 's/^import library_pb2 as library__pb2/from app.grpc_generated import library_pb2 as library__pb2/' \
        app/grpc_generated/library_pb2_grpc.py

# Copy the rest of the application source (after proto gen so cached layers help)
COPY . .

# HTTP gateway
EXPOSE 8000
# gRPC server (internal — bound to all interfaces for container networking)
EXPOSE 50051

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

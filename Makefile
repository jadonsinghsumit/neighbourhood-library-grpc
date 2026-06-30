################################################################################
#  Neighborhood Library Hub — Makefile
#
#  Targets
#  -------
#  make proto          Generate Python gRPC stubs from proto/library.proto
#                      Uses grpcio-tools (pip) — simplest cross-platform method
#  make proto-binary   Same but uses the stand-alone protoc binary + grpc plugin
#                      (see PROTOC_VERSION / PLUGIN_VERSION vars below)
#  make proto-install  Install grpcio-tools into the active Python environment
#  make clean-proto    Delete generated gRPC files
#  make run-backend    Start the FastAPI + gRPC server locally
#  make run-frontend   Start the Next.js dev server locally
#  make test           Run the backend test suite
#
################################################################################

# ── Paths ──────────────────────────────────────────────────────────────────────
PROTO_DIR        := backend/proto
PROTO_FILE       := $(PROTO_DIR)/library.proto
GENERATED_OUT    := backend/app/grpc_generated

# ── Stand-alone binary versions (used only by proto-binary target) ─────────────
# Check latest at https://github.com/protocolbuffers/protobuf/releases
PROTOC_VERSION   := 27.3
# Check latest at https://github.com/grpc/grpc/releases
GRPC_VERSION     := 1.65.1
PROTOC_OS        := linux-x86_64   # change to osx-x86_64 / osx-aarch_64 / win64
PROTOC_ZIP       := protoc-$(PROTOC_VERSION)-$(PROTOC_OS).zip
PROTOC_URL       := https://github.com/protocolbuffers/protobuf/releases/download/v$(PROTOC_VERSION)/$(PROTOC_ZIP)
GRPC_PLUGIN      := /tmp/grpc_python_plugin

.PHONY: proto proto-binary proto-install clean-proto run-backend run-frontend test help

# ── Default target ──────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  make proto          Generate pb2 stubs via grpcio-tools (recommended)"
	@echo "  make proto-binary   Generate pb2 stubs via stand-alone protoc binary"
	@echo "  make proto-install  pip install grpcio-tools"
	@echo "  make clean-proto    Remove generated files"
	@echo "  make run-backend    Start backend (uvicorn)"
	@echo "  make run-frontend   Start frontend (npm run dev)"
	@echo "  make test           Run pytest"
	@echo ""

# ── proto: generate via grpcio-tools (pip) ─────────────────────────────────────
#  This is the recommended method — no binary downloads needed.
#  Requires:  pip install grpcio-tools
proto:
	@echo "→ Generating gRPC Python stubs from $(PROTO_FILE) ..."
	@python -m grpc_tools.protoc \
		--proto_path=$(PROTO_DIR) \
		--python_out=$(GENERATED_OUT) \
		--grpc_python_out=$(GENERATED_OUT) \
		library.proto
	@# Fix the import in the generated grpc file so it works as a package
	@sed -i 's/^import library_pb2 as library__pb2/from app.grpc_generated import library_pb2 as library__pb2/' \
		$(GENERATED_OUT)/library_pb2_grpc.py
	@echo "✓ Generated: $(GENERATED_OUT)/library_pb2.py"
	@echo "✓ Generated: $(GENERATED_OUT)/library_pb2_grpc.py"

# ── proto-binary: generate via stand-alone protoc binary ───────────────────────
#  Downloads the official protoc binary + grpc_python_plugin.
#  Useful in CI / environments where pip install is not available.
proto-binary:
	@echo "→ Downloading protoc $(PROTOC_VERSION) for $(PROTOC_OS) ..."
	@mkdir -p /tmp/protoc-$(PROTOC_VERSION)
	@curl -sL $(PROTOC_URL) -o /tmp/$(PROTOC_ZIP)
	@unzip -oq /tmp/$(PROTOC_ZIP) -d /tmp/protoc-$(PROTOC_VERSION)
	@chmod +x /tmp/protoc-$(PROTOC_VERSION)/bin/protoc
	@echo "→ Locating grpc_python_plugin from grpcio-tools ..."
	@PLUGIN=$$(python -c "import grpc_tools, os; print(os.path.join(os.path.dirname(grpc_tools.__file__), '_protoc_compiler.*.so'))"); \
	 cp $$PLUGIN $(GRPC_PLUGIN) 2>/dev/null || true
	@echo "→ Running protoc ..."
	@/tmp/protoc-$(PROTOC_VERSION)/bin/protoc \
		--proto_path=$(PROTO_DIR) \
		--python_out=$(GENERATED_OUT) \
		--plugin=protoc-gen-grpc_python=$(GRPC_PLUGIN) \
		--grpc_python_out=$(GENERATED_OUT) \
		library.proto
	@sed -i 's/^import library_pb2 as library__pb2/from app.grpc_generated import library_pb2 as library__pb2/' \
		$(GENERATED_OUT)/library_pb2_grpc.py
	@echo "✓ Done."

# ── proto-install ───────────────────────────────────────────────────────────────
proto-install:
	pip install "grpcio-tools>=1.65.0"

# ── clean-proto ─────────────────────────────────────────────────────────────────
clean-proto:
	rm -f $(GENERATED_OUT)/library_pb2.py $(GENERATED_OUT)/library_pb2_grpc.py
	@echo "✓ Generated stubs removed."

# ── run-backend ─────────────────────────────────────────────────────────────────
run-backend:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# ── run-frontend ────────────────────────────────────────────────────────────────
run-frontend:
	cd frontend && npm run dev

# ── test ────────────────────────────────────────────────────────────────────────
test:
	cd backend && pytest -v

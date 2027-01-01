// The images of the platform: the one of its own code, and the ones of the AI services.
//
//   docker buildx bake -f docker-bake.hcl        all of them, for this machine
//   docker buildx bake -f docker-bake.hcl services only that one

variable "TAG" { default = "dev" }
variable "RELEASE" { default = "edge" }
// Besides TAG: `latest` in a release.
variable "ALSO" { default = "" }
variable "SOURCE" { default = "" }
variable "REVISION" { default = "" }

function "tags" {
  params = [name]
  result = compact(["queveai/${name}:${TAG}", ALSO == "" ? "" : "queveai/${name}:${ALSO}"])
}

group "default" {
  targets = ["queve-nano", "services", "services-documents", "services-media", "services-chat"]
}

target "image" {
  labels = {
    "org.opencontainers.image.source"   = SOURCE
    "org.opencontainers.image.revision" = REVISION
    "org.opencontainers.image.version"  = RELEASE
  }
}

target "queve-nano" {
  inherits = ["image"]
  context  = "."
  args     = { RELEASE = RELEASE }
  tags     = tags("queve-nano")
}

target "services" {
  inherits   = ["image"]
  context    = "ai-services"
  dockerfile = "platform-adapter/container/Dockerfile"
  args       = { SERVICES = "documents,media,chat,agentplugins,hello,summary_now,summary_page,summary_queue" }
  tags       = tags("queve-nano-services")
}

target "services-documents" {
  inherits = ["image"]
  context  = "ai-services/worker"
  target   = "exec-documents"
  contexts = {
    common     = "ai-services/packages/queve-common"
    documents  = "ai-services/services/documents/executor"
    conversion = "ai-services/gpu-services/conversion/executor"
  }
  tags = tags("queve-nano-services-documents")
}

target "services-media" {
  inherits = ["image"]
  context  = "ai-services/worker"
  target   = "exec-media"
  contexts = {
    common = "ai-services/packages/queve-common"
    media  = "ai-services/services/media/executor"
    speech = "ai-services/gpu-services/speech/executor"
  }
  tags = tags("queve-nano-services-media")
}

target "services-chat" {
  inherits = ["image"]
  context  = "ai-services/docker/chat"
  tags     = tags("queve-nano-services-chat")
}

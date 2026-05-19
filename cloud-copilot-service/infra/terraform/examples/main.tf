terraform {
  required_version = ">= 1.5.0"
  required_providers {
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2"
    }
  }
}

variable "name" {
  type        = string
  description = "VM / instance name prefix"
  default     = "cloud-copilot-example"
}

variable "region" {
  type        = string
  description = "Cloud region (replace with your provider)"
  default     = "us-east-1"
}

# Example stub: replace with aws_instance, azurerm_linux_virtual_machine, google_compute_instance, etc.
resource "null_resource" "vm_stub" {
  triggers = {
    name   = var.name
    region = var.region
  }

  provisioner "local-exec" {
    command = "echo \"Replace null_resource with real provider VM module (name=${var.name}, region=${var.region})\""
  }
}

output "stub_message" {
  value = "Replace infra/terraform/examples/main.tf with your cloud provider module; current file is a non-provisioning placeholder."
}

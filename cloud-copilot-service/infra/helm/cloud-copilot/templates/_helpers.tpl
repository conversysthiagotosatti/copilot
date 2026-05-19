{{- define "cloud-copilot.name" -}}
{{- default .Chart.Name .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "cloud-copilot.fullname" -}}
{{- printf "%s" (include "cloud-copilot.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "cloud-copilot.labels" -}}
app.kubernetes.io/name: {{ include "cloud-copilot.name" . }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

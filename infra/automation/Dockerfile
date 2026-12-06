FROM python:3.13-slim
ARG KUBECTL_VERSION=v1.36.1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git openjdk-21-jre-headless && rm -rf /var/lib/apt/lists/*
RUN curl -fsSLo /usr/local/bin/kubectl https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl \
 && curl -fsSLo /tmp/kubectl.sha256 https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256 \
 && echo "$(cat /tmp/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum -c - && chmod 755 /usr/local/bin/kubectl
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=aquasec/trivy:latest /usr/local/bin/trivy /usr/local/bin/trivy
RUN pip install --no-cache-dir 'ansible-core>=2.20,<2.21' 'kubernetes>=33,<37' 'PyYAML>=6' pip-audit requests docker
COPY ansible/requirements.yml /tmp/ansible-requirements.yml
RUN ansible-galaxy collection install -r /tmp/ansible-requirements.yml -p /usr/share/ansible/collections
RUN useradd --uid 10001 --create-home automation && mkdir -p /home/automation/agent && chown automation:automation /home/automation/agent
USER automation
WORKDIR /workspace
ENV ANSIBLE_CONFIG=/workspace/ansible/ansible.cfg
CMD ["ansible-playbook", "ansible/playbooks/preflight.yml"]

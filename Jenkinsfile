pipeline {
    agent { label 'shop-ci' }
    options { timestamps(); disableConcurrentBuilds(); timeout(time: 40, unit: 'MINUTES') }
    parameters {
        booleanParam(name: 'VERIFY_ROLLBACK', defaultValue: false,
            description: 'Intentional failed application rollout; restore prior images without schema downgrade')
    }
    environment {
        SHOP_IMAGE = "learning-shop-ci:build${BUILD_NUMBER}"
        ANSIBLE_CONFIG = "${WORKSPACE}/ansible/ansible.cfg"
        SHOP_URL = 'http://gateway.learning-shop.svc.cluster.local:8000'
    }
    stages {
        stage('Checkout local Git') {
            steps {
                sh '''
                  set -eu
                  test -d /source/objects
                  git config --global --add safe.directory /source
                  git init .
                  git fetch --no-tags /source refs/heads/main
                  git checkout --force --detach FETCH_HEAD
                  git rev-parse HEAD
                  mkdir -p artifacts
                '''
            }
        }
        stage('Dependencies and tests') {
            steps {
                sh '''
                  set -eu
                  python -m venv --system-site-packages .ci-venv
                  .ci-venv/bin/python -m pip install -r requirements-ci.txt
                  .ci-venv/bin/python -m pip check
                  .ci-venv/bin/python -m pytest -q --junitxml=artifacts/pytest.xml
                '''
            }
        }
        stage('Dependency security gate') {
            steps { sh '.ci-venv/bin/python -m pip_audit -r requirements.txt --format json --output artifacts/pip-audit.json' }
        }
        stage('Docker build') {
            steps {
                sh '.ci-venv/bin/python ci/guard_migrations.py'
                sh 'docker build -t "$SHOP_IMAGE" . && docker image save "$SHOP_IMAGE" -o artifacts/image.tar'
            }
        }
        stage('Image security gate') {
            steps { sh 'trivy image --input artifacts/image.tar --severity HIGH,CRITICAL --exit-code 1 --format json --output artifacts/trivy.json --timeout 10m' }
        }
        stage('Deliver to Minikube') {
            steps { sh 'curl --fail --silent --show-error -X POST "http://build-proxy:2375/learning-shop/load?tag=$SHOP_IMAGE"' }
        }
        stage('Ansible deploy and E2E') {
            steps {
                sh '''
                  set -eu
                  .ci-venv/bin/python ci/release.py snapshot
                  touch artifacts/deploy-started
                  ansible-playbook ansible/playbooks/preflight.yml
                  if [ "$VERIFY_ROLLBACK" = "true" ]; then
                    export SHOP_IMAGE=learning-shop-ci:intentional-missing-image
                  fi
                  ansible-playbook ansible/playbooks/deploy.yml
                  .ci-venv/bin/python ci/release.py verify
                '''
            }
        }
    }
    post {
        failure {
            sh '''
              if test -f artifacts/deploy-started && test -s artifacts/previous-images.json; then
                .ci-venv/bin/python ci/release.py rollback
              fi
            '''
        }
        always {
            junit testResults: 'artifacts/pytest.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'artifacts/*.json,artifacts/*.xml', allowEmptyArchive: true
        }
    }
}

FROM jenkins/jenkins:lts-jdk21
RUN jenkins-plugin-cli --plugins workflow-aggregator git credentials-binding junit timestamper
COPY infra/jenkins/init.groovy /usr/share/jenkins/ref/init.groovy.d/learning-shop.groovy

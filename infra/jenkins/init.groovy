import jenkins.model.Jenkins
import hudson.security.HudsonPrivateSecurityRealm
import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.slaves.DumbSlave
import hudson.slaves.JNLPLauncher
import hudson.slaves.RetentionStrategy
import hudson.model.Node
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition

def j = Jenkins.get()
j.setNumExecutors(0)
def realm = new HudsonPrivateSecurityRealm(false)
realm.createAccount('student', System.getenv('JENKINS_ADMIN_PASSWORD'))
j.setSecurityRealm(realm)
def auth = new FullControlOnceLoggedInAuthorizationStrategy()
auth.setAllowAnonymousRead(false)
j.setAuthorizationStrategy(auth)
if (j.getNode('shop-ci') == null) {
    def node = new DumbSlave('shop-ci', 'Restricted project agent', '/home/automation/agent', '1',
        Node.Mode.NORMAL, 'shop-ci', new JNLPLauncher(), new RetentionStrategy.Always(), [])
    j.addNode(node)
}
new File('/run/bootstrap/agent-secret').text = j.getComputer('shop-ci').getJnlpMac()
def job = j.getItem('learning-shop') ?: j.createProject(WorkflowJob, 'learning-shop')
job.setDefinition(new CpsFlowDefinition(new File('/bootstrap/Jenkinsfile').text, true))
job.save()
j.save()

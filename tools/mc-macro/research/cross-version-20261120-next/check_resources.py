"""Load only our reader classes from real jars; never load Minecraft or attach."""
from pathlib import Path
import json,os,subprocess
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.build/candidates/cross-version-20261120-next'
old=ROOT/'.build/candidates/cross-version-20261120/app/mcPvPmax.app/Contents/Resources/compat'
new=OUT/'app/mcPvPmax.app/Contents/Resources/compat'
def agent(directory):return directory/json.loads((directory/'runtime.json').read_text())['agentJar']
jdk=Path('/Users/a15356015027/Library/Java/JavaVirtualMachines/ms-21.0.12.1/Contents/Home/bin')
classes=OUT/'resource-admission';classes.mkdir(exist_ok=True)
env=dict(os.environ,TMPDIR=str(OUT/'tmp'))
subprocess.run([str(jdk/'javac'),'--release','8','-d',str(classes),str(ROOT/'Tests/CompatAgent/ResourceAdmissionTest.java')],env=env,check=True)
client=next(line.split('\t')[2] for line in (ROOT/'compat/profiles/1.14.4.map').read_text().splitlines() if line.startswith('c\tnet.minecraft.client.Minecraft\t'))
subprocess.run([str(jdk/'java'),'-cp',str(classes),'local.mcmacro.ResourceAdmissionTest',str(agent(old)),str(agent(new)),client],env=env,check=True)

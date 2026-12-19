import { spawn } from 'node:child_process';

const host = process.env.RESCUE_DOCKER_HOST || 'npipe:////./pipe/dockerDesktopLinuxEngine';
const container = process.env.RESCUE_FREPPLE_CONTAINER || 'bayhack-frepple-native';

// Each invocation gets a fresh native engine process and isolated scenario models.
function runDockerJson(args, input) {
  return new Promise((resolve, reject) => {
    const child = spawn('docker', ['--host', host, 'exec', '-i', container, ...args], {
      windowsHide: true,
      env: { ...process.env, DOCKER_CONFIG: process.env.RESCUE_DOCKER_CONFIG || 'D:\\Codex工具\\temp\\frepple-docker-config' },
      stdio: ['pipe', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';
    const timer = setTimeout(() => { child.kill(); reject(new Error('frePPLe 原生求解器超时')); }, 45000);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', chunk => { stdout += chunk; });
    child.stderr.on('data', chunk => { stderr += chunk; });
    child.on('error', error => { clearTimeout(timer); reject(error); });
    child.stdin.on('error', error => { clearTimeout(timer); reject(error); });
    child.on('close', code => {
      clearTimeout(timer);
      const resultLine = stdout.split(/\r?\n/).find(line => line.startsWith('RESCUE_RESULT='));
      try {
        if (!resultLine) throw new Error(`原生求解器未返回结果 (${code})：${(stderr || stdout).slice(-1800)}`);
        const result = JSON.parse(resultLine.slice('RESCUE_RESULT='.length));
        if (code !== 0 || result.error) throw new Error(`原生求解失败：${result.error || stderr.slice(-1000)}`);
        resolve(result);
      } catch (error) { reject(error); }
    });
    child.stdin.end(input);
  });
}

export function runNative(payload) {
  return runDockerJson(['/usr/bin/frepple', '/rescue/native_plan.py'], JSON.stringify(payload));
}

export function readNativeData() {
  return runDockerJson(['/usr/bin/frepplectl', 'shell', '-c', 'exec(open("/rescue/native_data.py").read())'], '');
}

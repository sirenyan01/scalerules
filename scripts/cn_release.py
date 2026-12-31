#!/usr/bin/env python3
"""Trusted controls for the Chinese fork's scheduled release pipeline."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

STATE = Path('automation/release-state.json')
OUT = Path(os.environ.get('CN_RELEASE_WORK', 'release-work'))
VERSION = re.compile(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)')


def run(*args, capture=True, check=True, **kwargs):
    result = subprocess.run(args, text=True, encoding='utf-8', capture_output=capture, check=check, **kwargs)
    return result.stdout.strip() if capture else result.returncode


def api(path, optional=False):
    for attempt in range(5):
        result = subprocess.run(['gh', 'api', path], text=True, encoding='utf-8', capture_output=True)
        if not result.returncode:
            return json.loads(result.stdout)
        if optional and '404' in result.stderr:
            return None
        transient = re.search(r'EOF|timed? out|timeout|connection|HTTP 5\d\d', result.stderr, re.I)
        if transient and attempt < 4:
            time.sleep(attempt + 1)
            continue
        raise RuntimeError('GitHub API failed: ' + path + '\n' + result.stderr)


def find_release(repo, tag):
    """The tag endpoint does not expose drafts, even to their owner."""
    release = api(f'repos/{repo}/releases/tags/{tag}', optional=True)
    if release:
        return release
    page = 1
    while True:
        releases = api(f'repos/{repo}/releases?per_page=100&page={page}')
        match = next((item for item in releases if item['tag_name'] == tag), None)
        if match:
            return match
        if len(releases) < 100:
            return None
        page += 1


def version_tuple(value):
    match = VERSION.fullmatch(value)
    if not match:
        raise ValueError('A stable three-component version is required: ' + value)
    return tuple(map(int, match.groups()))


def next_version(current, upstream):
    major, minor, patch = version_tuple(current)
    return '.'.join(map(str, max((major, minor, patch + 1), version_tuple(upstream))))


def output(**values):
    for key, value in values.items():
        if '\n' in str(value):
            raise ValueError('Multiline workflow output rejected')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as file:
            for key, value in values.items():
                file.write(f'{key}={value}\n')
    print(json.dumps(values))


def plan(force=False):
    config = json.loads(STATE.read_text(encoding='utf-8'))
    repo = os.environ.get('GITHUB_REPOSITORY', 'sirenyan01/scalerules')
    if repo != 'sirenyan01/scalerules':
        raise ValueError('This workflow can only publish the intended Chinese fork')
    latest = api(f'repos/{config["upstream_repository"]}/releases/latest')
    tag = latest['tag_name']
    version_tuple(tag)
    if latest['draft'] or latest['prerelease']:
        raise ValueError('Refusing an unstable upstream release')
    published = find_release(repo, f'v{config["fork_version"]}')
    same_upstream = tag == config['upstream_tag']
    if same_upstream and published and not published['draft'] and not force:
        output(needed='false', reason='No new upstream stable release')
        return
    fork_version = config['fork_version']
    if (published and not published['draft']) or not same_upstream or force:
        fork_version = next_version(fork_version, tag)
    base = run('git', 'rev-parse', 'HEAD')
    OUT.mkdir(parents=True, exist_ok=True)
    run('git', 'fetch', '--no-tags', 'https://github.com/' + config['upstream_repository'] + '.git',
        f'refs/tags/{tag}')
    upstream_sha = run('git', 'rev-parse', 'FETCH_HEAD^{commit}')
    metadata = {
        'base_sha': base, 'upstream_tag': tag, 'upstream_commit': upstream_sha,
        'upstream_url': latest['html_url'], 'version': fork_version,
        'package': config['package'], 'certificate_sha256': config['certificate_sha256'],
        'repository': repo,
    }
    (OUT / 'plan.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    output(needed='true', version=fork_version, base_sha=base, upstream_tag=tag)


def replace_once(path, pattern, replacement):
    file = Path(path)
    text = file.read_text(encoding='utf-8')
    text, count = re.subn(pattern, lambda _: replacement, text)
    if count != 1:
        raise ValueError(f'Upstream structure changed; manual review needed: {path}')
    file.write_text(text, encoding='utf-8')


def merge():
    meta = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
    run('git', 'config', 'user.name', 'ScaleRules CN automation')
    run('git', 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    result = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', meta['upstream_commit']],
                            text=True, capture_output=True)
    # Workflows and release controls always come from our trusted default branch.
    protected = ['.github/workflows', 'automation', 'scripts/cn_release.py',
                 'scripts/cn_translate.py', 'scripts/test_cn_automation.py', 'scripts/check_translations.py']
    for path in protected:
        run('git', 'restore', '--source=' + meta['base_sha'], '--staged', '--worktree', '--', path)
    conflicts = run('git', 'diff', '--name-only', '--diff-filter=U').splitlines()
    allowed = {'android/src/main/res/values/strings.xml', 'android/src/main/res/values/string-arrays.xml'}
    for path in conflicts:
        if path not in allowed:
            raise RuntimeError('Upstream merge conflict; last release is retained: ' + path)
        run('git', 'checkout', '--theirs', '--', path)
        run('git', 'add', '--', path)
    if result.returncode and not conflicts:
        raise RuntimeError('Upstream merge failed: ' + result.stderr)
    # Reapply the small, explicit fork identity overlay; retain all network behavior.
    replace_once('android/build.gradle.kts', r'applicationId = "[^"]+"',
                 'applicationId = "io.github.sirenyan01.scalerules"')
    replace_once('android/src/main/java/com/tailscale/ipn/updates/Release.kt',
                 r'const val REPOSITORY = "[^"]+"',
                 'const val REPOSITORY = "https://github.com/sirenyan01/scalerules"')
    replace_once('android/src/main/java/com/tailscale/ipn/updates/Release.kt',
                 r'const val API = "[^"]+"',
                 'const val API = "https://api.github.com/repos/sirenyan01/scalerules/releases/latest"')
    replace_once('android/src/main/res/values/strings.xml',
                 r'<string name="app_name" translatable="false">[^<]+</string>',
                 '<string name="app_name" translatable="false">ScaleRules 中文版</string>')
    config = json.loads(STATE.read_text(encoding='utf-8'))
    config.update(upstream_tag=meta['upstream_tag'], upstream_commit=meta['upstream_commit'],
                  fork_version=meta['version'])
    STATE.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')


def candidate():
    meta = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
    run('git', 'add', '--update')
    run('git', 'add', 'automation', 'android/src/main/res/values-zh-rCN')
    run('git', 'diff', '--cached', '--check')
    run('git', 'commit', '--allow-empty', '-m',
        f'Release Chinese {meta["version"]} from upstream {meta["upstream_tag"]}')
    meta['source_commit'] = run('git', 'rev-parse', 'HEAD')
    (OUT / 'plan.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    run('git', 'bundle', 'create', str(OUT / 'source.bundle'), 'HEAD')
    output(source_sha=meta['source_commit'], version=meta['version'], base_sha=meta['base_sha'])


def sign():
    import base64
    import tempfile
    meta = json.loads(Path('candidate/plan.json').read_text(encoding='utf-8'))
    if meta['source_commit'] != os.environ['EXPECTED_SOURCE_SHA']:
        raise ValueError('Unexpected build source')
    config = json.loads(STATE.read_text(encoding='utf-8'))
    if meta['package'] != config['package'] or meta['certificate_sha256'] != config['certificate_sha256']:
        raise ValueError('Build identity does not match the pinned release configuration')
    tools = Path(os.environ['ANDROID_HOME']) / 'build-tools/36.0.0'
    dist = Path('signed'); dist.mkdir(exist_ok=True)
    apk = dist / f'scalerules-{meta["version"]}.apk'
    with tempfile.TemporaryDirectory() as private:
        key = Path(private) / 'release.p12'
        os.chmod(private, 0o700)
        key.write_bytes(base64.b64decode(os.environ['CN_KEYSTORE_BASE64'], validate=True))
        os.chmod(key, 0o600)
        unsigned = Path('unsigned/android-release-unsigned.apk')
        if not unsigned.is_file() or unsigned.stat().st_size > 150 * 1024 * 1024:
            raise ValueError('Missing or oversized APK')
        aligned = Path(private) / 'aligned.apk'
        run(str(tools / 'zipalign'), '-P', '16', '-f', '4', str(unsigned), str(aligned))
        run(str(tools / 'apksigner'), 'sign', '--ks', str(key), '--ks-type', 'PKCS12',
            '--ks-key-alias', 'scalerules-cn', '--ks-pass', 'env:CN_KEYSTORE_PASSWORD',
            '--key-pass', 'env:CN_KEYSTORE_PASSWORD', '--v4-signing-enabled', 'false',
            '--out', str(apk), str(aligned))
        verification = run(str(tools / 'apksigner'), 'verify', '--verbose', '--print-certs', str(apk))
        certs = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)$', verification, re.M)
        if certs != [config['certificate_sha256']]:
            raise ValueError('Signing certificate mismatch')
        badging = run(str(tools / 'aapt2'), 'dump', 'badging', str(apk))
        if (f"package: name='{config['package']}'" not in badging or
                f"versionName='{meta['version']}'" not in badging.splitlines()[0] or
                'application-debuggable' in badging or "'zh-CN'" not in badging):
            raise ValueError('APK identity, Chinese resources or release mode check failed')
        run(str(tools / 'zipalign'), '-c', '-P', '16', '4', str(apk))
    meta['apk_sha256'] = hashlib.sha256(apk.read_bytes()).hexdigest()
    meta['apk_size'] = apk.stat().st_size
    (dist / 'build-info.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    (dist / 'SHA256SUMS').write_text(meta['apk_sha256'] + '  ' + apk.name + '\n', encoding='utf-8')
    (dist / 'signing-certificate-sha256.txt').write_text(config['certificate_sha256'] + '\n')
    print('Release APK identity, Chinese resources, signature and alignment verified.')


def publish():
    meta = json.loads(Path('signed/build-info.json').read_text(encoding='utf-8'))
    if meta['source_commit'] != os.environ['EXPECTED_SOURCE_SHA']:
        raise ValueError('Release source mismatch')
    config = json.loads(STATE.read_text(encoding='utf-8'))
    if meta['certificate_sha256'] != config['certificate_sha256'] or meta['package'] != config['package']:
        raise ValueError('Release identity mismatch')
    apk = Path('signed') / f'scalerules-{meta["version"]}.apk'
    if hashlib.sha256(apk.read_bytes()).hexdigest() != meta['apk_sha256']:
        raise ValueError('Release APK checksum mismatch')
    repo = os.environ['GITHUB_REPOSITORY']
    tag = 'v' + meta['version']
    old = find_release(repo, tag)
    if old and not old['draft']:
        raise ValueError('Refusing to overwrite an existing published release')
    tag_ref = api(f'repos/{repo}/git/ref/tags/{tag}', optional=True)
    if tag_ref and tag_ref['object']['sha'] != meta['source_commit']:
        raise ValueError('The release tag already points to different source; refusing to move it')
    remote_sha = api(f'repos/{repo}/git/ref/heads/main')['object']['sha']
    if remote_sha not in (meta['base_sha'], meta['source_commit']):
        raise ValueError('main changed during the build; refusing to replace it. Rerun from the new main.')
    # Normal fast-forward only. Never use force push or rewrite published history.
    run('git', 'fetch', 'candidate/source.bundle', 'HEAD')
    if run('git', 'rev-parse', 'FETCH_HEAD') != meta['source_commit']:
        raise ValueError('Source bundle does not match the tested commit')
    run('git', 'merge-base', '--is-ancestor', meta['base_sha'], meta['source_commit'])
    if remote_sha != meta['source_commit']:
        run('git', 'push', 'origin', meta['source_commit'] + ':refs/heads/main')
    report = json.loads(run('git', 'show', meta['source_commit'] + ':automation/translation-report.json'))
    notes = (
        f'# ScaleRules 中文版 {meta["version"]}\n\n'
        f'- 上游正式版：[{meta["upstream_tag"]}]({meta["upstream_url"]})\n'
        '- 简体中文界面；保留现有人工译文，仅补齐新增或变更的资源。\n'
        f'- 本次自动翻译资源：{len(report["machine_translated"])} 项。机器翻译可能存在措辞不自然，欢迎反馈。\n'
        '- 已通过翻译覆盖与占位符检查、Android 单元测试、发行构建及关键 lint 检查。\n'
        '- 与此前中文版使用相同签名，可直接覆盖安装，保留账号和规则；无需卸载。\n'
        '- 安装下方 `.apk` 文件。`Source code` 是源码，校验文件无需安装。\n\n'
        f'源码提交：`{meta["source_commit"]}`\n'
    )
    Path('release-notes.md').write_text(notes, encoding='utf-8')
    if not old:
        run('gh', 'release', 'create', tag, '--repo', repo, '--target', meta['source_commit'],
            '--title', f'ScaleRules 中文版 {meta["version"]}', '--notes-file', 'release-notes.md', '--draft')
    existing_assets = {item['name']: item for item in (old or {}).get('assets', [])}
    pending = [path for path in sorted(Path('signed').iterdir())
               if existing_assets.get(path.name, {}).get('digest') !=
               'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()]
    if pending:
        run('gh', 'release', 'upload', tag, *map(str, pending), '--repo', repo, '--clobber')
    else:
        print('All draft assets already match the verified files; no upload needed.')
    release = find_release(repo, tag)
    if not release:
        raise ValueError('Uploaded release draft not found')
    release = api(f'repos/{repo}/releases/{release["id"]}')
    assets = {a['name']: a for a in release['assets']}
    if assets.get(apk.name, {}).get('digest') != 'sha256:' + meta['apk_sha256']:
        raise ValueError('Uploaded APK digest mismatch; release remains a draft')
    run('gh', 'release', 'edit', tag, '--repo', repo, '--draft=false', '--latest',
        '--target', meta['source_commit'],
        '--notes-file', 'release-notes.md')
    print(f'https://github.com/{repo}/releases/tag/{tag}')


def keepalive():
    """Keep a quiet public fork active without rebuilding or changing the APK."""
    run('git', 'fetch', 'origin', 'main')
    run('git', 'checkout', '--detach', 'FETCH_HEAD')
    last_commit = int(run('git', 'log', '-1', '--format=%ct'))
    if time.time() - last_commit < 28 * 24 * 60 * 60:
        print('Repository activity is recent; no maintenance commit needed.')
        return
    run('git', 'config', 'user.name', 'ScaleRules CN automation')
    run('git', 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    run('git', 'commit', '--allow-empty', '-m', 'Maintain scheduled upstream checks (no app changes)')
    run('git', 'push', 'origin', 'HEAD:refs/heads/main')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['plan', 'merge', 'candidate', 'sign', 'publish', 'keepalive'])
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if args.command == 'plan':
        plan(args.force)
    else:
        globals()[args.command]()

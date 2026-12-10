// GitHub App として Issue を作る。
//   - JWT（RS256）を WebCrypto で署名 → インストールトークンを発行 → Issue 作成
//   - 秘密鍵は GitHub がくれる PEM（"BEGIN RSA PRIVATE KEY" = PKCS#1）をそのまま使える

export interface GitHubConfig {
  appId: string;
  installationId: string;
  privateKeyPem: string;
  owner: string;
  repo: string;
}

const GH_API = 'https://api.github.com';
const GH_HEADERS = {
  Accept: 'application/vnd.github+json',
  'X-GitHub-Api-Version': '2022-11-28',
  'User-Agent': 'dobadoba-discord-bridge',
};

// ---------- base64 ----------
function b64urlFromBytes(bytes: Uint8Array): string {
  let s = '';
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function b64urlFromString(str: string): string {
  return b64urlFromBytes(new TextEncoder().encode(str));
}
function bytesFromB64(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

// ---------- PEM → PKCS#8 DER ----------
function derLength(n: number): Uint8Array {
  if (n < 0x80) return new Uint8Array([n]);
  const bytes: number[] = [];
  while (n > 0) {
    bytes.unshift(n & 0xff);
    n >>= 8;
  }
  return new Uint8Array([0x80 | bytes.length, ...bytes]);
}
function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((a, p) => a + p.length, 0));
  let o = 0;
  for (const p of parts) {
    out.set(p, o);
    o += p.length;
  }
  return out;
}
function tlv(tag: number, body: Uint8Array): Uint8Array {
  return concat(new Uint8Array([tag]), derLength(body.length), body);
}

/** PKCS#1（RSA PRIVATE KEY）を PKCS#8（PRIVATE KEY）に包む */
function pkcs1ToPkcs8(pkcs1: Uint8Array): Uint8Array {
  const version = new Uint8Array([0x02, 0x01, 0x00]); // INTEGER 0
  // SEQUENCE { OID 1.2.840.113549.1.1.1 (rsaEncryption), NULL }
  const algId = new Uint8Array([
    0x30, 0x0d, 0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00,
  ]);
  return tlv(0x30, concat(version, algId, tlv(0x04, pkcs1)));
}

export function pemToPkcs8Der(pem: string): Uint8Array {
  // シークレットに改行が "\n" の文字列で入っていても扱えるようにする
  const text = pem.replace(/\\n/g, '\n').trim();
  const m = text.match(/-----BEGIN ([A-Z ]+)-----([\s\S]+?)-----END \1-----/);
  if (!m) throw new Error('GITHUB_APP_PRIVATE_KEY が PEM 形式ではありません');
  const der = bytesFromB64(m[2].replace(/\s+/g, ''));
  if (m[1] === 'RSA PRIVATE KEY') return pkcs1ToPkcs8(der);
  if (m[1] === 'PRIVATE KEY') return der;
  throw new Error(`未対応の鍵の種類です: ${m[1]}`);
}

// ---------- JWT ----------
export async function createAppJwt(appId: string, privateKeyPem: string, nowSec = Math.floor(Date.now() / 1000)): Promise<string> {
  const key = await crypto.subtle.importKey(
    'pkcs8',
    pemToPkcs8Der(privateKeyPem),
    { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
    false,
    ['sign'],
  );
  const header = b64urlFromString(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  // GitHub の推奨: iat は時計ずれ対策で60秒前、exp は最長10分
  const payload = b64urlFromString(JSON.stringify({ iat: nowSec - 60, exp: nowSec + 540, iss: appId }));
  const data = new TextEncoder().encode(`${header}.${payload}`);
  const sig = new Uint8Array(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, data));
  return `${header}.${payload}.${b64urlFromBytes(sig)}`;
}

async function ghFetch(url: string, init: RequestInit): Promise<any> {
  const res = await fetch(url, init);
  const text = await res.text();
  if (!res.ok) throw new Error(`GitHub API ${res.status}: ${text.slice(0, 300)}`);
  return text ? JSON.parse(text) : null;
}

/** このリポジトリの Issue だけを書ける、短命のトークンを発行する */
async function installationToken(cfg: GitHubConfig): Promise<string> {
  const jwt = await createAppJwt(cfg.appId, cfg.privateKeyPem);
  const json = await ghFetch(`${GH_API}/app/installations/${cfg.installationId}/access_tokens`, {
    method: 'POST',
    headers: { ...GH_HEADERS, Authorization: `Bearer ${jwt}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ repositories: [cfg.repo], permissions: { issues: 'write' } }),
  });
  return json.token as string;
}

export interface CreatedIssue {
  number: number;
  url: string;
}

/**
 * Issue を作ってからラベルを付ける。
 * ラベル付けを別の呼び出しにするのは、claude.yml が「labeled」イベントで確実に起動するようにするため。
 */
export async function createIssueWithLabel(
  cfg: GitHubConfig,
  title: string,
  body: string,
  label: string,
): Promise<CreatedIssue> {
  const token = await installationToken(cfg);
  const headers = { ...GH_HEADERS, Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
  const base = `${GH_API}/repos/${cfg.owner}/${cfg.repo}`;
  const issue = await ghFetch(`${base}/issues`, { method: 'POST', headers, body: JSON.stringify({ title, body }) });
  await ghFetch(`${base}/issues/${issue.number}/labels`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ labels: [label] }),
  });
  return { number: issue.number, url: issue.html_url };
}

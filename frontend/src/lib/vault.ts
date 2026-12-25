/**
 * Encrypted storage bridge for Android: keeps AI keys and the PC pairing key in
 * Android Keystore (AES-256-GCM via BrainPlugin.kt) instead of plain text in
 * localStorage, while keeping synchronous reads via an in-memory cache hydrated
 * at startup. On the PC browser / non-Android builds, localStorage behavior stays
 * unchanged so existing flows and Vitest suites work without Tauri.
 */
import { invoke } from '@tauri-apps/api/core';

export const LINK_STORAGE = 'ultron.phone';
export const PC_KEYS_STORAGE = 'ultron.phone.pckeys';
export const LINK_SECRET_KEYS = ['key', 'nvidia', 'openrouter', 'google', 'claude', 'openai', 'cloudKey'] as const;
export type LinkSecretKey = (typeof LINK_SECRET_KEYS)[number];
export type LinkSecrets = Partial<Record<LinkSecretKey, string>>;

export type VaultPcKeys = {
  nvidia?: string;
  openrouter?: string;
  google?: string;
  claude?: string;
  openai?: string;
  other?: { base: string; key: string; model: string };
  paid_available?: string[];
};

type VaultPayload = {
  linkSecrets?: LinkSecrets;
  pcKeys?: VaultPcKeys;
};

export const onPhoneApp = (): boolean =>
  typeof window !== 'undefined' &&
  !!(window as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__ &&
  typeof navigator !== 'undefined' &&
  /Android/i.test(navigator.userAgent);

let cache: { linkSecrets: LinkSecrets; pcKeys: VaultPcKeys } = { linkSecrets: {}, pcKeys: {} };
let keystoreWritable = true;
let secretsTouched = false;
let pcKeysTouched = false;
let writeChain: Promise<void> = Promise.resolve();

export const useVault = (): boolean => onPhoneApp() && keystoreWritable;

function hasAnyValue(o: Record<string, unknown>): boolean {
  return Object.values(o).some((v) => (Array.isArray(v) ? v.length > 0 : !!v));
}

function persistVault(): Promise<void> {
  const empty = !hasAnyValue(cache.linkSecrets) && !hasAnyValue(cache.pcKeys);
  const data = empty ? '' : JSON.stringify(cache);
  const next = writeChain
    .catch(() => undefined)
    .then(() => invoke('plugin:ultronbrain|vaultset', { data }).then(() => undefined));
  writeChain = next.catch(() => undefined);
  return next;
}

function safeParse<T extends object>(raw: string | null): Partial<T> {
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? (parsed as Partial<T>) : {};
  } catch {
    return {};
  }
}

/** Hydrate in-memory secrets from Android Keystore and migrate any legacy plaintext keys out of localStorage. */
export async function hydrateVault(): Promise<void> {
  if (!onPhoneApp()) return;
  let fromVault: VaultPayload = {};
  try {
    const res = await invoke<{ data?: string }>('plugin:ultronbrain|vaultget');
    fromVault = safeParse<VaultPayload>(res?.data ?? '');
  } catch {
    fromVault = {};
  }

  let legacyLinkRaw: Record<string, unknown> = {};
  let hasLegacyLinkSecrets = false;
  const legacyLinkSecrets: LinkSecrets = {};
  let legacyPcKeys: VaultPcKeys = {};
  let hasLegacyPcKeys = false;

  if (typeof localStorage !== 'undefined') {
    legacyLinkRaw = safeParse<Record<string, unknown>>(localStorage.getItem(LINK_STORAGE));
    for (const k of LINK_SECRET_KEYS) {
      const val = legacyLinkRaw[k];
      if (typeof val === 'string' && val) {
        legacyLinkSecrets[k] = val;
        hasLegacyLinkSecrets = true;
      }
      delete legacyLinkRaw[k];
    }
    const rawPc = localStorage.getItem(PC_KEYS_STORAGE);
    if (rawPc) {
      legacyPcKeys = safeParse<VaultPcKeys>(rawPc) as VaultPcKeys;
      hasLegacyPcKeys = true;
    }
  }

  if (!secretsTouched) cache.linkSecrets = { ...legacyLinkSecrets, ...(fromVault.linkSecrets ?? {}) };
  if (!pcKeysTouched) cache.pcKeys = { ...legacyPcKeys, ...(fromVault.pcKeys ?? {}) };

  if (hasLegacyLinkSecrets || hasLegacyPcKeys) {
    try {
      await persistVault();
      if (typeof localStorage !== 'undefined') {
        if (hasLegacyLinkSecrets) localStorage.setItem(LINK_STORAGE, JSON.stringify(legacyLinkRaw));
        if (hasLegacyPcKeys) localStorage.removeItem(PC_KEYS_STORAGE);
      }
    } catch {
      // Keystore write failed: keep the legacy plain entries in localStorage and fall back to it.
      keystoreWritable = false;
    }
  }
}

export function getLinkSecrets(): LinkSecrets {
  if (useVault()) return { ...cache.linkSecrets };
  if (typeof localStorage === 'undefined') return {};
  const parsed = safeParse<Record<string, unknown>>(localStorage.getItem(LINK_STORAGE));
  const out: LinkSecrets = {};
  for (const k of LINK_SECRET_KEYS) {
    const val = parsed[k];
    if (typeof val === 'string' && val) out[k] = val;
  }
  return out;
}

export async function saveLinkSecrets(
  secrets: LinkSecrets,
  publicPart?: Record<string, unknown>,
  fullFallback?: Record<string, unknown>,
): Promise<void> {
  if (!useVault()) {
    if (fullFallback && typeof localStorage !== 'undefined') localStorage.setItem(LINK_STORAGE, JSON.stringify(fullFallback));
    return;
  }
  secretsTouched = true;
  cache.linkSecrets = { ...secrets };
  if (publicPart && typeof localStorage !== 'undefined') {
    const existing = safeParse<Record<string, unknown>>(localStorage.getItem(LINK_STORAGE));
    const legacy: Record<string, unknown> = {};
    for (const k of LINK_SECRET_KEYS) if (typeof existing[k] === 'string' && existing[k]) legacy[k] = existing[k];
    // Preserve any unmigrated plaintext secrets in localStorage until persistVault() resolves.
    localStorage.setItem(LINK_STORAGE, JSON.stringify({ ...publicPart, ...legacy }));
  }
  try {
    await persistVault();
    if (publicPart && typeof localStorage !== 'undefined') localStorage.setItem(LINK_STORAGE, JSON.stringify(publicPart));
  } catch {
    keystoreWritable = false;
    if (fullFallback && typeof localStorage !== 'undefined') localStorage.setItem(LINK_STORAGE, JSON.stringify(fullFallback));
  }
}

export function getPhonePairKey(): string {
  if (useVault()) return cache.linkSecrets.key || '';
  if (typeof localStorage === 'undefined') return '';
  return safeParse<{ key?: string }>(localStorage.getItem(LINK_STORAGE)).key || '';
}

export function readVaultPcKeys(): VaultPcKeys {
  if (useVault()) return { ...cache.pcKeys };
  if (typeof localStorage === 'undefined') return {};
  return safeParse<VaultPcKeys>(localStorage.getItem(PC_KEYS_STORAGE)) as VaultPcKeys;
}

export async function writeVaultPcKeys(pc: VaultPcKeys): Promise<void> {
  if (!useVault()) {
    if (typeof localStorage !== 'undefined') localStorage.setItem(PC_KEYS_STORAGE, JSON.stringify(pc));
    return;
  }
  pcKeysTouched = true;
  cache.pcKeys = { ...pc };
  try {
    await persistVault();
    try {
      if (typeof localStorage !== 'undefined') localStorage.removeItem(PC_KEYS_STORAGE);
    } catch {
      /* ignore */
    }
  } catch {
    keystoreWritable = false;
    if (typeof localStorage !== 'undefined') localStorage.setItem(PC_KEYS_STORAGE, JSON.stringify(pc));
  }
}

export async function clearVaultPcKeys(): Promise<void> {
  if (!useVault()) {
    if (typeof localStorage !== 'undefined') localStorage.removeItem(PC_KEYS_STORAGE);
    return;
  }
  pcKeysTouched = true;
  cache.pcKeys = {};
  try {
    await persistVault();
  } catch {
    keystoreWritable = false;
  } finally {
    try {
      if (typeof localStorage !== 'undefined') localStorage.removeItem(PC_KEYS_STORAGE);
    } catch {
      /* ignore */
    }
  }
}

/** Test helper: clear in-memory vault cache between unit tests. */
export function resetVaultCache(): void {
  cache = { linkSecrets: {}, pcKeys: {} };
  keystoreWritable = true;
  secretsTouched = false;
  pcKeysTouched = false;
  writeChain = Promise.resolve();
}

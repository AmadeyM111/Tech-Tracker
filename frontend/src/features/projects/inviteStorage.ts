const KEY = "gtrack.invite.token";
const TOKEN_RE = /^[A-Za-z0-9_-]{16,128}$/;

export function isInviteToken(value: string): boolean {
  return TOKEN_RE.test(value);
}

export function readInviteToken(): string | null {
  try {
    const value = sessionStorage.getItem(KEY);
    if (value === null || !isInviteToken(value)) return null;
    return value;
  } catch {
    return null;
  }
}

export function saveInviteToken(token: string): void {
  if (!isInviteToken(token)) return;
  try {
    sessionStorage.setItem(KEY, token);
  } catch {
    // sessionStorage may be unavailable (private mode).
  }
}

export function clearInviteToken(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}

export function invitePath(token: string): string {
  return `/invite/${token}`;
}

export function inviteUrl(token: string, origin: string = window.location.origin): string {
  return `${origin}${invitePath(token)}`;
}

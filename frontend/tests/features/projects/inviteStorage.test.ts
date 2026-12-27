import { afterEach, describe, expect, it } from "vitest";

import {
  clearInviteToken,
  invitePath,
  inviteUrl,
  isInviteToken,
  readInviteToken,
  saveInviteToken,
} from "../../../src/features/projects/inviteStorage";

describe("inviteStorage (039)", () => {
  afterEach(() => {
    clearInviteToken();
  });

  it("saves and reads a valid token", () => {
    saveInviteToken("abcdefghijklmnopqrstuvwxyz012345");
    expect(readInviteToken()).toBe("abcdefghijklmnopqrstuvwxyz012345");
    expect(invitePath("abcdefghijklmnopqrstuvwxyz012345")).toBe("/invite/abcdefghijklmnopqrstuvwxyz012345");
    expect(inviteUrl("tok_1234567890abcdef", "https://example.test")).toBe(
      "https://example.test/invite/tok_1234567890abcdef",
    );
  });

  it("rejects a token with other characters", () => {
    expect(isInviteToken("abc/def")).toBe(false);
    saveInviteToken("not valid");
    expect(readInviteToken()).toBeNull();
  });
});

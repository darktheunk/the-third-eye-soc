import test from "node:test";
import assert from "node:assert/strict";
import { readOAuthCallback } from "../src/context/oauthCallback.js";

test("extracts a session before routing and strips tokens", () => {
  const callback = readOAuthCallback("http://localhost:5173/login#access_token=test&refresh_token=refresh&provider_token=private");
  assert.deepEqual(callback, {cleanPath: "/login", session: {access_token:"test", refresh_token:"refresh"}});
});

test("signup denial is visible for either callback format", () => {
  for (const separator of ["#", "?"]) {
    const callback = readOAuthCallback("https://example.org/login" + separator + "error=access_denied&error_code=signup_disabled");
    assert.match(callback.error, /invite/);
    assert.equal(callback.cleanPath, "/login");
    assert.equal(callback.session, undefined);
  }
});

test("ordinary routes leave stored session restoration alone", () => {
  assert.equal(readOAuthCallback("https://example.org/dashboard"), null);
});

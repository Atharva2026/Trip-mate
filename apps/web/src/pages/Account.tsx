import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, auth, setAuth } from "../lib/api";

export function Account() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [who, setWho] = useState(auth());
  const go = useMutation({
    mutationFn: () =>
      mode === "login"
        ? api.login(email, password)
        : api.register(email, password),
    onSuccess: (a) => {
      setAuth(a);
      setWho(a);
    },
  });
  if (who)
    return (
      <div className="mx-auto max-w-sm px-4 pt-12">
        <h1 className="display text-3xl font-medium">Signed in</h1>
        <p className="mt-2 text-ink-2">
          {who.user.email}. Plans you create now are saved to this account.
        </p>
        <button
          type="button"
          onClick={() => {
            setAuth(null);
            setWho(null);
          }}
          className="mt-6 rounded-lg px-4 py-2 text-ink-2 ring-1 ring-line hover:bg-card"
        >
          Sign out
        </button>
      </div>
    );
  return (
    <div className="mx-auto max-w-sm px-4 pt-12">
      <h1 className="display text-3xl font-medium">
        {mode === "login" ? "Sign in" : "Create an account"}
      </h1>
      <p className="mt-2 text-ink-2">
        You don't need an account to rehearse a trip. Sign in to keep your trips
        across devices.
      </p>
      <form
        className="mt-6 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          go.mutate();
        }}
      >
        <label className="block text-sm">
          <span className="text-ink-2">Email</span>
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-card px-3 py-2"
          />
        </label>
        <label className="block text-sm">
          <span className="text-ink-2">Password (8 characters or more)</span>
          <input
            type="password"
            required
            minLength={8}
            autoComplete={
              mode === "login" ? "current-password" : "new-password"
            }
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-card px-3 py-2"
          />
        </label>
        {go.isError && (
          <p className="text-sm text-red">{(go.error as Error).message}</p>
        )}
        <button
          type="submit"
          disabled={go.isPending}
          className="w-full rounded-full bg-marigold px-4 py-2.5 font-semibold text-ink hover:bg-marigold-2 disabled:opacity-60"
        >
          {mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      <button
        type="button"
        onClick={() => setMode(mode === "login" ? "register" : "login")}
        className="mt-4 text-sm text-route underline"
      >
        {mode === "login"
          ? "New here? Create an account"
          : "Have an account? Sign in"}
      </button>
    </div>
  );
}

import { useState, FormEvent } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, LockKeyhole, Download, CheckCircle2 } from "lucide-react";
import { base, post } from "./api";
import { Logo, Art } from "./common";

export function Access({ page }: { page: string }) {
  const [note, setNote] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [token] = useState(() => location.hash.slice(1));
  const sign = page === "register",
    pub = page === "public",
    verify = page === "verify",
    forgot = page === "forgot-password",
    reset = page === "reset";
  const title = sign
    ? "Create your account"
    : pub
      ? "A file for you"
      : verify
        ? "Verify your email"
        : forgot
          ? "Forgot password?"
          : reset
            ? "Choose a password"
            : "Welcome back";
  const action = sign
    ? "Create account"
    : pub
      ? "Download file"
      : verify
        ? "Verify email"
        : forgot
          ? "Send reset link"
          : reset
            ? "Update password"
            : "Sign in";
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (pub) {
        const r = await post("/public/transfers", { token, ...data });
        setNote(r.name + " · Version " + r.number);
        location.assign(base + "/public/transfers/" + r.id + "/download");
      } else {
        const r = await post("/auth/" + page, { ...data, token });
        if (r.verification_required)
          setNote("Check your email to verify your account.");
        else if (forgot) setNote(r.message);
        else if (reset || verify) setNote("All set. You can sign in now.");
        else location.assign("/drive");
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="access">
      <section>
        <Logo />
        <div className="formwrap">
          <h1>{title}</h1>
          <p>
            {sign
              ? "Start your private drive."
              : pub
                ? "This link opens a specific version of a shared file."
                : verify
                  ? "Confirm ownership of your CloudBox account."
                  : forgot
                    ? "Enter your email to receive a one-time link."
                    : reset
                      ? "Use at least 10 characters."
                      : "Sign in to access your files."}
          </p>
          {note ? (
            <div className="notice" role="status">
              <CheckCircle2 />
              {note}
            </div>
          ) : (
            <form onSubmit={submit}>
              {sign && (
                <label>
                  Full name
                  <input
                    name="name"
                    required
                    maxLength={100}
                    autoComplete="name"
                    placeholder="Alex Morgan"
                  />
                </label>
              )}
              {!pub && !reset && !verify && (
                <label>
                  Email address
                  <input
                    name="email"
                    required
                    type="email"
                    autoComplete="email"
                    placeholder="you@example.com"
                  />
                </label>
              )}
              {!forgot && !verify && (
                <label>
                  {pub ? "Link password (if required)" : "Password"}
                  <input
                    name="password"
                    type="password"
                    required={!pub}
                    placeholder={
                      sign || reset
                        ? "At least 10 characters"
                        : "Enter password"
                    }
                    minLength={sign || reset ? 10 : undefined}
                    autoComplete={
                      sign || reset ? "new-password" : "current-password"
                    }
                  />
                </label>
              )}
              {page === "login" && (
                <Link className="self-end" to="/forgot-password">
                  Forgot password?
                </Link>
              )}
              {error && (
                <p className="error" role="alert">
                  {error}
                </p>
              )}
              <button disabled={busy} className="primary">
                {action}
                {pub ? <Download /> : <ArrowRight />}
              </button>
            </form>
          )}
          {!pub && (
            <div className="text-center mt-7">
              {page === "login" ? (
                <>
                  New to CloudBox? <Link to="/register">Create account</Link>
                </>
              ) : (
                <>
                  Already have an account? <Link to="/login">Sign in</Link>
                </>
              )}
            </div>
          )}
        </div>
        <small>
          <LockKeyhole size={15} /> Private by default
        </small>
      </section>
      <aside>
        <Art />
        <h2>Your files, in one place.</h2>
        <p>
          Organize your work, revisit past versions,
          <br />
          and choose who gets access.
        </p>
      </aside>
    </main>
  );
}

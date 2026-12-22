import { useState, useEffect, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  X,
  Download,
  RotateCcw,
  Link2,
  History,
  Upload,
  Copy,
  Trash2,
} from "lucide-react";
import { api, base, Item, post, bytes, date, Account, save } from "./api";
import { Modal, Glyph } from "./common";
export type Action = (fn: () => Promise<unknown>) => Promise<void>;
function Preview({ i }: { i: Item }) {
  const [src, set] = useState("");
  useEffect(() => {
    let active = true,
      url = "";
    async function load() {
      const data = await api<Blob>("/files/" + i.id + "/preview");
      if (i.mime === "application/pdf") {
        const pdf = await import("pdfjs-dist");
        pdf.GlobalWorkerOptions.workerSrc = (
          await import("pdfjs-dist/build/pdf.worker.min.mjs?url")
        ).default;
        const doc = await pdf.getDocument({
          data: await data.arrayBuffer(),
          disableFontFace: true,
        }).promise;
        const page = await doc.getPage(1);
        const viewport = page.getViewport({ scale: 1 });
        const canvas = document.createElement("canvas");
        const scaled = page.getViewport({
          scale: Math.min(740 / viewport.width, 1100 / viewport.height),
        });
        canvas.width = scaled.width;
        canvas.height = scaled.height;
        await page.render({ canvas, viewport: scaled }).promise;
        if (active) set(canvas.toDataURL());
        await doc.destroy();
      } else if (i.mime === "text/plain") {
        const text = await data.slice(0, 64000).text();
        if (active) set(text);
      } else if (active) {
        url = URL.createObjectURL(data);
        set(url);
      }
    }
    load().catch(() => active && set("unavailable"));
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [i.id, i.version]);
  if (!src || src === "unavailable")
    return (
      <div className="placeholder">
        <Glyph i={i} size={50} />
        <span>{src ? "Preview unavailable" : "Loading preview…"}</span>
      </div>
    );
  return i.mime === "text/plain" ? (
    <pre>{src}</pre>
  ) : i.mime === "application/pdf" ? (
    <iframe
      title="PDF first page"
      sandbox=""
      srcDoc={
        '<style>body{margin:0}img{width:100%}</style><img alt="First page" src="' +
        src +
        '">'
      }
    />
  ) : (
    <img className="preview" alt={i.name} src={src} />
  );
}
export function Details({
  i,
  close,
  act,
  replace,
}: {
  i: Item;
  close: () => void;
  act: Action;
  replace: (files: FileList) => void;
}) {
  const path = "/files/" + i.id;
  const { data, error } = useQuery({
    queryKey: ["versions", i.id],
    queryFn: () => api(path + "/versions"),
  });
  const [share, setShare] = useState(false),
    [url, setUrl] = useState(""),
    [message, setMessage] = useState("");
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      className="drawer"
      aria-label="File details"
    >
      <div className="flex justify-between items-center mb-5">
        <h2 className="truncate">{i.name}</h2>
        <button aria-label="Close details" onClick={close}>
          <X />
        </button>
      </div>
      <Preview i={i} />
      <p>
        {bytes(i.size)} · {i.mime} · {i.scan}
      </p>
      <div className="flex gap-2 my-5">
        <button className="primary" onClick={() => setShare(true)}>
          <Link2 />
          Share
        </button>
        <a className="secondary" href={base + path + "/download"}>
          <Download />
          Download
        </a>
      </div>
      <h3>
        <History />
        Version history
      </h3>
      <label className="link my-4">
        <Upload />
        Upload new version
        <input
          className="sr-only"
          type="file"
          onChange={(e) => {
            if (e.target.files) replace(e.target.files);
            close();
          }}
        />
      </label>
      {error && <p role="alert">{error.message}</p>}
      {data?.map((v: any) => (
        <div key={v.id} className="row">
          <div>
            <b>
              Version {v.number}
              {v.current ? " · Current" : ""}
            </b>
            <p>
              {bytes(v.size)} · {date(v.created)}
            </p>
            <details>
              <summary>SHA-256</summary>
              <small className="break-all">{v.checksum}</small>
            </details>
          </div>
          <a
            aria-label={"Download version " + v.number}
            href={base + path + "/download?version_id=" + v.id}
          >
            <Download />
          </a>
          {!v.current && (
            <button
              aria-label={"Restore version " + v.number}
              onClick={() => {
                close();
                void act(() => post(path + "/versions/" + v.id + "/restore"));
              }}
            >
              <RotateCcw />
            </button>
          )}
        </div>
      ))}
      {share && (
        <Modal
          title={"Share version " + i.number}
          close={() => {
            setShare(false);
            setUrl("");
            setMessage("");
          }}
        >
          {url ? (
            <>
              <p>Save this link now. It won’t appear again.</p>
              <input
                aria-label="Share link"
                readOnly
                value={url}
                onFocus={(e) => e.target.select()}
              />
              <button
                className="primary mt-3"
                onClick={() =>
                  navigator.clipboard
                    .writeText(url)
                    .then(() => setMessage("Link copied"))
                }
              >
                <Copy />
                Copy link
              </button>
            </>
          ) : (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const values = Object.fromEntries(
                  new FormData(e.currentTarget),
                );
                try {
                  const g = await post(path + "/shares", {
                    version_id: i.version,
                    hours: Number(values.hours),
                    recipient: values.email || null,
                    cap: Number(values.cap) || null,
                    password: values.password || null,
                  });
                  if (g.url) setUrl(g.url);
                  else setMessage("Shared with " + values.email);
                } catch (e: any) {
                  setMessage(e.message);
                }
              }}
            >
              <label>
                Recipient email (leave blank for public link)
                <input name="email" type="email" />
              </label>
              <label>
                Expires in hours
                <input
                  name="hours"
                  type="number"
                  min="1"
                  max="8760"
                  defaultValue="24"
                  required
                />
              </label>
              <label>
                Download limit (optional)
                <input name="cap" type="number" min="1" />
              </label>
              <label>
                Public link password (optional)
                <input name="password" type="password" minLength={8} />
              </label>
              <p>Revoking access cannot recall downloaded copies.</p>
              <button className="primary">Create share</button>
            </form>
          )}
          {message && <p role="status">{message}</p>}
        </Modal>
      )}
    </dialog>
  );
}

export function Extra({
  section,
  user,
  usage,
  act,
}: {
  section: string;
  user: Account;
  usage: any;
  act: Action;
}) {
  const qc = useQueryClient();
  const path =
    section === "settings"
      ? "/me/sessions"
      : section === "admin"
        ? "/admin/users"
        : section === "storage"
          ? "/me/activity"
          : "/shares/" + section;
  const { data, error, isPending } = useQuery({
    queryKey: [path],
    queryFn: () => api(path),
  });
  const stats = useQuery({
    queryKey: ["stats"],
    queryFn: () => api("/admin/usage"),
    enabled: section === "admin",
  });
  const events = useQuery({
    queryKey: ["events"],
    queryFn: () => api("/admin/events"),
    enabled: section === "admin",
  });
  if (error) return <p className="error">{error.message}</p>;
  if (isPending) return <p>Loading…</p>;
  if (section === "settings")
    return (
      <div className="panel">
        <h2>{user.email}</h2>
        <p>
          {user.verified
            ? "Email verified"
            : user.local
              ? "Verification links are in backend/.private/mailbox."
              : "Check your inbox."}
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const name = new FormData(e.currentTarget).get("name");
            void act(() => api("/me", "PATCH", { name }));
          }}
        >
          <label>
            Display name
            <input name="name" defaultValue={user.name} required />
          </label>
          <button className="primary">Save changes</button>
        </form>
        <h3>Sessions</h3>
        {data.map((s: any) => (
          <div className="row" key={s.id}>
            {date(s.created)}{" "}
            {s.current ? (
              "This device"
            ) : (
              <button
                onClick={() => act(() => api(path + "/" + s.id, "DELETE"))}
              >
                Revoke
              </button>
            )}
          </div>
        ))}
      </div>
    );
  if (section === "storage")
    return (
      <div className="panel">
        {usage &&
          ["active", "historical", "trashed", "reserved"].map((k) => (
            <div className="row capitalize" key={k}>
              {k}
              <b>{bytes(usage[k])}</b>
            </div>
          ))}
        <h3>Recent activity</h3>
        {data.map((e: any) => (
          <p key={e.id}>
            {date(e.created)} · {e.action.replaceAll("_", " ")}
          </p>
        ))}
      </div>
    );
  if (section === "admin")
    return (
      <div className="panel">
        <p>
          {stats.data?.accounts} accounts · {bytes(stats.data?.bytes || 0)} ·{" "}
          {stats.data?.versions} versions
        </p>
        {data.map((u: any) => (
          <div key={u.id} className="row">
            {u.email}{" "}
            {u.id !== user.id && (
              <>
                <button
                  onClick={() => {
                    const quota = prompt("Quota in bytes", String(u.quota));
                    if (quota)
                      void act(() =>
                        api(path + "/" + u.id, "PATCH", {
                          quota: Number(quota),
                        }),
                      );
                  }}
                >
                  {bytes(u.quota)}
                </button>
                <button
                  onClick={() =>
                    act(() =>
                      api(path + "/" + u.id, "PATCH", {
                        suspended: !u.suspended,
                      }),
                    )
                  }
                >
                  {u.suspended ? "Activate" : "Suspend"}
                </button>
              </>
            )}
          </div>
        ))}
        <h3>Operational events</h3>
        {events.data?.map((e: any) => (
          <p key={e.id}>
            {e.action} · {date(e.created)}
          </p>
        ))}
      </div>
    );
  return (
    <div className="panel">
      {!data.length && <p>No shares yet.</p>}
      {data.map((g: any) => (
        <div key={g.id} className="row">
          <div>
            <b>
              {g.name} · Version {g.number}
            </b>
            <p>
              {g.email || "Public link"} · {g.downloads} downloads · Expires{" "}
              {date(g.expires)}
            </p>
          </div>
          {section === "outgoing" ? (
            <button
              className="secondary"
              onClick={() => act(() => api("/shares/" + g.id, "DELETE"))}
            >
              <Trash2 />
              Revoke
            </button>
          ) : (
            <button
              onClick={() =>
                act(async () => {
                  save(await post("/shares/" + g.id + "/download"), g.name);
                  await qc.invalidateQueries();
                })
              }
            >
              Download
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CloudUpload, X, RotateCcw, CheckCircle2 } from "lucide-react";
import { api, Upload, Page } from "./api";
type Job = {
  file: File;
  key: string;
  parent: string | null;
  target?: string;
  progress: number;
  error?: string;
  controller: AbortController;
  id?: string;
};
async function fingerprint(file: File) {
  const hashes = [];
  for (let start = 0; start < file.size; start += 6291456)
    hashes.push(
      await crypto.subtle.digest(
        "SHA-256",
        await file.slice(start, start + 6291456).arrayBuffer(),
      ),
    );
  const result = await crypto.subtle.digest(
    "SHA-256",
    await new Blob(hashes).arrayBuffer(),
  );
  return Array.from(new Uint8Array(result), (x) =>
    x.toString(16).padStart(2, "0"),
  ).join("");
}
export function useUploads(parent: string | null, max: number) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const qc = useQueryClient();
  const pending = useQuery({
    queryKey: ["pending"],
    queryFn: () => api<Upload[]>("/uploads"),
  });
  function update(job: Job, patch: Partial<Job>) {
    Object.assign(job, patch);
    setJobs((old) => [...old]);
  }
  function remove(job: Job) {
    job.controller.abort();
    setJobs((old) => old.filter((j) => j !== job));
    if (job.id && job.progress < 100) void cancel(job.id);
  }
  async function cancel(id: string) {
    await api("/uploads/" + id, "DELETE");
    await qc.invalidateQueries();
  }
  async function run(job: Job, resume?: Upload) {
    const file = job.file;
    const controller = new AbortController();
    const signal = controller.signal;
    update(job, { controller, error: undefined, progress: 0 });
    try {
      if (file.size > max) throw Error("This file exceeds your upload limit.");
      const hash = await fingerprint(file);
      signal.throwIfAborted();
      if (resume && resume.fingerprint !== hash)
        throw Error("Select the original file to resume.");
      let u =
        resume ||
        pending.data?.find(
          (x) =>
            x.fingerprint === hash &&
            x.name === file.name &&
            x.target === (job.target || null) &&
            x.parent === job.parent,
        );
      if (job.id && !u) {
        const old = await api<Upload>("/uploads/" + job.id).catch(
          () => undefined,
        );
        if (old?.state === "pending") u = old;
      }
      let name = file.name;
      while (!u) {
        try {
          u = await api<Upload>("/uploads", "POST", {
            name,
            parent: job.parent,
            size: file.size,
            fingerprint: hash,
            target: job.target,
          });
        } catch (e: any) {
          if (e.code !== "duplicate") throw e;
          const page = await api<Page>(
            "/drive?q=" +
              encodeURIComponent(name) +
              (job.parent ? "&parent_id=" + job.parent : ""),
          );
          const existing = page.items.find(
            (i) =>
              i.name.toLowerCase() === name.toLowerCase() && i.kind === "file",
          );
          if (
            existing &&
            confirm(
              "Upload as a new version of " +
                existing.name +
                "? Choose Cancel to rename.",
            )
          )
            job.target = existing.id;
          else {
            const renamed = prompt("Save with a new name", name);
            if (!renamed) {
              remove(job);
              return;
            }
            name = renamed;
          }
        }
      }
      update(job, { id: u.id });
      if (signal.aborted) {
        await cancel(u.id);
        return;
      }
      const path = "/uploads/" + u.id;
      for (let start = 0, n = 1; start < file.size; start += u.chunk, n++) {
        if (!u.parts.includes(n))
          await api(
            path + "/parts/" + n,
            "PUT",
            file.slice(start, start + u.chunk),
            signal,
          );
        update(job, {
          progress: Math.min(
            99,
            Math.round((100 * (start + u.chunk)) / file.size),
          ),
        });
      }
      await api(path + "/complete", "POST", undefined, signal);
      update(job, { progress: 100 });
    } catch (e: any) {
      if (!signal.aborted) update(job, { error: e.message });
    } finally {
      void qc.invalidateQueries();
    }
  }
  function add(files: FileList, target?: string, resume?: Upload) {
    for (const file of Array.from(files)) {
      const job: Job = {
        key: crypto.randomUUID(),
        parent: resume?.parent ?? parent,
        target,
        file,
        progress: 0,
        controller: new AbortController(),
      };
      setJobs((old) => [...old, job]);
      void run(job, resume);
    }
  }
  const others =
    pending.data?.filter((u) => !jobs.some((j) => j.id === u.id)) || [];
  const queue = jobs.length + others.length > 0 && (
    <section className="queue" aria-live="polite">
      <strong>
        <CloudUpload /> Transfers
      </strong>
      {jobs.map((j) => (
        <div key={j.key}>
          <span className="truncate">{j.file.name}</span>
          {j.error ? (
            <button aria-label="Retry" onClick={() => run(j)}>
              <RotateCcw />
            </button>
          ) : j.progress === 100 ? (
            <CheckCircle2 color="green" />
          ) : (
            <progress value={j.progress} max={100} aria-label={j.file.name} />
          )}
          <button
            aria-label={j.progress === 100 ? "Dismiss" : "Cancel upload"}
            onClick={() => remove(j)}
          >
            <X />
          </button>
          {j.error && <p className="error">{j.error}</p>}
        </div>
      ))}
      {others.map((u) => (
        <div key={u.id}>
          <span className="truncate">{u.name}</span>
          <label className="link">
            Resume
            <input
              type="file"
              className="sr-only"
              onChange={(e) =>
                e.target.files && add(e.target.files, u.target || undefined, u)
              }
            />
          </label>
          <button aria-label="Cancel transfer" onClick={() => cancel(u.id)}>
            <X />
          </button>
        </div>
      ))}
    </section>
  );
  return { add, queue };
}

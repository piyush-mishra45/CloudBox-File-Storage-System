import { useState, useEffect, useRef } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  useInfiniteQuery,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  HardDrive,
  Clock3,
  Star,
  Users,
  Send,
  Trash2,
  Settings,
  Shield,
  Database,
  LogOut,
  Search,
  Menu,
  FolderPlus,
  Upload,
  LayoutGrid,
  List,
  SlidersHorizontal,
  ChevronRight,
  ArrowDown,
  ArrowUp,
  Pencil,
  Copy,
  FolderInput,
  RotateCcw,
  Download,
  X,
} from "lucide-react";
import { Logo, Glyph, Modal, Art } from "./common";
import { api, post, bytes, date, Account, Item, Page, base } from "./api";
import { Details, Extra } from "./panels";
import { useUploads } from "./uploads";
const nav = [
  ["drive", "My Drive", HardDrive],
  ["recent", "Recent", Clock3],
  ["favorites", "Starred", Star],
  ["incoming", "Shared with me", Users],
  ["outgoing", "Shared by me", Send],
  ["trash", "Trash", Trash2],
  ["storage", "Storage", Database],
  ["settings", "Settings", Settings],
  ["admin", "Admin", Shield],
] as const;
const listing = ["drive", "recent", "favorites", "search", "trash"];
export function Drive({ user }: { user: Account }) {
  const { pathname, search } = useLocation(),
    go = useNavigate(),
    qc = useQueryClient();
  const section = pathname.slice(1),
    p = new URLSearchParams(search),
    parent = p.get("folder"),
    term = p.get("q") || "";
  const trash = section === "trash",
    show = listing.includes(section),
    home = section === "drive";
  const [menu, openMenu] = useState(false),
    [grid, toggle] = useState(false),
    [selected, pick] = useState<string[]>([]),
    [detail, setDetail] = useState<Item>(),
    [modal, setModal] = useState(""),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [filters, filter] = useState(false),
    [criteria, apply] = useState(""),
    [sort, order] = useState("name"),
    [desc, reverse] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const { add, queue } = useUploads(parent, user.maxFile);
  const storage = useQuery({
    queryKey: ["storage"],
    queryFn: () => api("/me/storage"),
  }).data;
  const path =
    "/" +
    section +
    "?sort=" +
    sort +
    "&desc=" +
    desc +
    (parent ? "&parent_id=" + parent : "") +
    "&q=" +
    encodeURIComponent(term) +
    "&" +
    criteria;
  const result = useInfiniteQuery({
    queryKey: ["list", path],
    enabled: show,
    initialPageParam: "",
    queryFn: ({ pageParam }) =>
      api<Page>(path + "&cursor=" + (pageParam || "")).catch(async (e) => {
        if (!pageParam && e.code === "validation") return api<Page>(path);
        throw e;
      }),
    getNextPageParam: (last) => last.cursor || undefined,
  });
  const rows = result.data?.pages.flatMap((page) => page.items) || [],
    crumbs = result.data?.pages[0].breadcrumbs || [];
  const chosen = rows.filter((i) => selected.includes(i.id)),
    first = chosen[0];
  const folders = useInfiniteQuery({
    queryKey: ["destinations"],
    enabled: modal === "Move" || modal === "Restore",
    initialPageParam: "",
    queryFn: ({ pageParam }) =>
      api<Page>("/search?kind=folder&limit=200&cursor=" + pageParam),
    getNextPageParam: (last) => last.cursor || undefined,
  });
  useEffect(() => {
    openMenu(false);
    pick([]);
    setDetail(undefined);
    setMessage("");
    apply("");
    filter(false);
    order(section === "recent" ? "modified" : "name");
    reverse(section === "recent");
  }, [pathname, search]);
  async function act(fn: () => Promise<unknown>) {
    try {
      setError("");
      setMessage("");
      await fn();
      setModal("");
      pick([]);
      await qc.invalidateQueries();
    } catch (e: any) {
      setError(e.message);
    }
  }
  const endpoint = (i: Item) => "/" + i.kind + "s/" + i.id;
  function open(i: Item) {
    if (trash) pick([i.id]);
    else if (i.kind === "folder") go("/drive?folder=" + i.id);
    else setDetail(i);
  }
  function batch(op: string, values: any = {}) {
    void act(async () => {
      const outcomes: string[] = [];
      for (const i of chosen) {
        try {
          if (op === "Trash") await post("/items/" + i.id + "/trash");
          if (op === "Delete forever")
            await api("/trash/" + i.id + "?confirm=true", "DELETE");
          if (op === "Restore")
            await post("/trash/" + i.id + "/restore", values);
          if (op === "Move" || op === "Rename")
            await api(endpoint(i), "PATCH", values);
          if (op === "Copy")
            await post(endpoint(i) + "/copy", { ...values, parent: i.parent });
          outcomes.push(i.name + " ✓");
        } catch (e: any) {
          if (chosen.length === 1) throw e;
          outcomes.push(i.name + " – " + e.message);
        }
      }
      setMessage(
        outcomes.join(" · ") +
          (op === "Delete forever" ? " · Queued for cleanup." : ""),
      );
    });
  }
  function dialog(name: string) {
    setError("");
    setModal(name);
  }
  const title = nav.find((x) => x[0] === section)?.[1] || "Search results";
  return (
    <div className="shell">
      <aside className={"rail " + (menu ? "visible" : "")}>
        <div className="flex justify-between">
          <Logo />
          <button
            className="mobile"
            aria-label="Close navigation"
            onClick={() => openMenu(false)}
          >
            <X />
          </button>
        </div>
        <nav>
          {nav
            .filter(([key]) => key !== "admin" || user.admin)
            .map(([key, title, Icon]) => (
              <NavLink to={"/" + key} key={key}>
                <Icon />
                {title}
              </NavLink>
            ))}
        </nav>
        {storage && (
          <NavLink className="meter" to="/storage">
            <b>Storage</b>
            <progress
              aria-label="Storage"
              max={storage.quota || 1}
              value={storage.used}
            />
            <small>
              {bytes(storage.used)} of {bytes(storage.quota)} used
            </small>
          </NavLink>
        )}
        <button
          className="logout"
          onClick={() =>
            act(async () => {
              await post("/auth/logout");
              location.assign("/login");
            })
          }
        >
          <LogOut />
          Sign out
        </button>
      </aside>
      <main
        className="workspace"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (home) add(e.dataTransfer.files);
          else setError("Open My Drive to upload files.");
        }}
      >
        <header>
          <button
            className="mobile"
            aria-label="Navigation"
            onClick={() => openMenu(true)}
          >
            <Menu />
          </button>
          <form
            key={term}
            className="search"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              go(
                "/search?q=" +
                  encodeURIComponent(
                    String(new FormData(e.currentTarget).get("q")),
                  ),
              );
            }}
          >
            <Search />
            <input
              aria-label="Search files"
              placeholder="Search files and folders"
              name="q"
              defaultValue={term}
            />
          </form>
          <button className="profile" onClick={() => go("/settings")}>
            <span>{user.name.slice(0, 1).toUpperCase()}</span>
            <b>{user.name}</b>
          </button>
        </header>
        <section className="content">
          <div className="toolbar">
            <h1>
              {crumbs.length ? (
                <>
                  <button onClick={() => go("/drive")}>My Drive</button>
                  {crumbs.map((c) => (
                    <span key={c.id}>
                      <ChevronRight />
                      <button onClick={() => go("/drive?folder=" + c.id)}>
                        {c.name}
                      </button>
                    </span>
                  ))}
                </>
              ) : (
                title
              )}
            </h1>
            {home && (
              <div className="tools">
                <button
                  className="secondary"
                  onClick={() => dialog("New folder")}
                >
                  <FolderPlus />
                  New folder
                </button>
                <button
                  className="primary"
                  onClick={() => input.current?.click()}
                >
                  <Upload />
                  Upload
                </button>
                <input
                  hidden
                  ref={input}
                  aria-label="Upload files"
                  type="file"
                  multiple
                  onChange={(e) => {
                    if (e.target.files) add(e.target.files);
                    e.target.value = "";
                  }}
                />
              </div>
            )}
          </div>
          {!modal && error && (
            <div className="error" role="alert">
              {error}
              <button onClick={() => setError("")}>
                <X />
              </button>
            </div>
          )}
          {message && (
            <div className="notice" role="status">
              {message}
              <button onClick={() => setMessage("")}>
                <X />
              </button>
            </div>
          )}
          {!show ? (
            <Extra {...{ section, user, act, usage: storage }} />
          ) : (
            <>
              <div className="controls">
                <div className="tools">
                  {chosen.length ? (
                    <>
                      <button onClick={() => pick([])}>
                        <X />
                        {chosen.length} selected
                      </button>
                      {trash ? (
                        <>
                          <button onClick={() => dialog("Restore")}>
                            <RotateCcw />
                            Restore
                          </button>
                          <button onClick={() => dialog("Delete forever")}>
                            <Trash2 />
                            Delete forever
                          </button>
                        </>
                      ) : (
                        <>
                          {chosen.length === 1 && (
                            <>
                              <button onClick={() => dialog("Rename")}>
                                <Pencil />
                                Rename
                              </button>
                              {first.kind === "file" && (
                                <button onClick={() => dialog("Copy")}>
                                  <Copy />
                                  Copy
                                </button>
                              )}
                            </>
                          )}
                          <button onClick={() => dialog("Move")}>
                            <FolderInput />
                            Move
                          </button>
                          <button onClick={() => batch("Trash")}>
                            <Trash2 />
                            Trash
                          </button>
                        </>
                      )}
                    </>
                  ) : (
                    <button onClick={() => filter(!filters)}>
                      <SlidersHorizontal />
                      Filters{criteria && " •"}
                    </button>
                  )}
                </div>
                <div className="toggle">
                  <button
                    aria-label="List"
                    aria-pressed={!grid}
                    onClick={() => toggle(false)}
                  >
                    <List />
                  </button>
                  <button
                    aria-label="Grid"
                    aria-pressed={grid}
                    onClick={() => toggle(true)}
                  >
                    <LayoutGrid />
                  </button>
                </div>
              </div>
              {filters && (
                <form
                  className="filters"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const params = new URLSearchParams();
                    new FormData(e.currentTarget).forEach((v, k) => {
                      if (v) params.set(k, String(v));
                    });
                    apply(params.toString());
                  }}
                >
                  <label>
                    Type
                    <select name="kind">
                      <option value="">All</option>
                      <option value="file">File</option>
                      <option value="folder">Folder</option>
                    </select>
                  </label>
                  <label>
                    Min bytes
                    <input name="minimum" min="0" type="number" />
                  </label>
                  <label>
                    Max bytes
                    <input name="maximum" min="0" type="number" />
                  </label>
                  <label>
                    Modified since
                    <input type="date" name="after" />
                  </label>
                  <button className="secondary">Apply</button>
                  <button type="reset" onClick={() => apply("")}>
                    Clear
                  </button>
                </form>
              )}
              {result.isPending ? (
                <p>Loading files…</p>
              ) : result.error ? (
                <p role="alert" className="error">
                  {result.error.message}
                </p>
              ) : !rows.length ? (
                <div className="empty">
                  <Art />
                  <h2>{home ? "This folder is empty" : "No items here"}</h2>
                  <p>
                    {home
                      ? "Drop files here or use Upload to get started."
                      : "Try a different view or filter."}
                  </p>
                </div>
              ) : (
                <>
                  <div className="filehead">
                    <input
                      type="checkbox"
                      aria-label="Select all"
                      checked={chosen.length === rows.length}
                      onChange={(e) =>
                        pick(e.target.checked ? rows.map((i) => i.id) : [])
                      }
                    />
                    {["name", "modified", "size"].map((k) => (
                      <button
                        key={k}
                        onClick={() => {
                          reverse(sort === k ? !desc : false);
                          order(k);
                        }}
                      >
                        {k}
                        {sort === k && (desc ? <ArrowDown /> : <ArrowUp />)}
                      </button>
                    ))}
                  </div>
                  <div className={grid ? "cards" : "list"}>
                    {rows.map((i) => (
                      <div
                        key={i.id}
                        className={
                          "file " + (selected.includes(i.id) ? "selected" : "")
                        }
                      >
                        <input
                          type="checkbox"
                          aria-label={"Select " + i.name}
                          checked={selected.includes(i.id)}
                          onChange={(e) =>
                            pick(
                              e.target.checked
                                ? [...selected, i.id]
                                : selected.filter((id) => id !== i.id),
                            )
                          }
                        />
                        <button className="filename" onClick={() => open(i)}>
                          <Glyph i={i} size={grid ? 46 : 23} />
                          <span className="truncate">{i.name}</span>
                        </button>
                        <span className="time">{date(i.modified)}</span>
                        <span className="size">
                          {i.kind === "file" ? bytes(i.size) : "—"}
                        </span>
                        {!trash && (
                          <div className="tools">
                            {i.kind === "file" && (
                              <a
                                aria-label={"Download " + i.name}
                                href={base + "/files/" + i.id + "/download"}
                              >
                                <Download />
                              </a>
                            )}
                            <button
                              aria-label={"Star " + i.name}
                              aria-pressed={i.starred}
                              onClick={() =>
                                act(() =>
                                  api(endpoint(i), "PATCH", {
                                    starred: !i.starred,
                                  }),
                                )
                              }
                            >
                              <Star
                                fill={i.starred ? "#ffba32" : "none"}
                                color={i.starred ? "#d49113" : undefined}
                              />
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                  {result.hasNextPage && (
                    <button onClick={() => result.fetchNextPage()}>
                      Load more
                    </button>
                  )}
                </>
              )}
            </>
          )}
        </section>
      </main>
      {detail && (
        <Details
          i={detail}
          close={() => setDetail(undefined)}
          act={act}
          replace={(files) => add(files, detail.id)}
        />
      )}
      {modal && (
        <Modal
          title={modal}
          close={() => {
            setModal("");
            setError("");
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const values: any = Object.fromEntries(
                new FormData(e.currentTarget),
              );
              if (values.parent === "original") delete values.parent;
              else if (values.parent === "root") values.parent = null;
              if (!values.name) delete values.name;
              if (modal === "New folder")
                void act(() => post("/folders", { ...values, parent }));
              else batch(modal, values);
            }}
          >
            {["Rename", "New folder", "Copy"].includes(modal) ||
            (modal === "Restore" && chosen.length === 1) ? (
              <label>
                Name
                <input
                  name="name"
                  maxLength={220}
                  required
                  defaultValue={
                    modal === "New folder"
                      ? ""
                      : (modal === "Copy" ? "Copy of " : "") + first?.name
                  }
                />
              </label>
            ) : null}
            {["Move", "Restore"].includes(modal) && (
              <>
                <label>
                  Destination
                  <select name="parent">
                    {modal === "Restore" && (
                      <option value="original">Original location</option>
                    )}
                    <option value="root">My Drive</option>
                    {folders.data?.pages
                      .flatMap((p) => p.items)
                      .filter((i) => !selected.includes(i.id))
                      .map((i) => (
                        <option value={i.id} key={i.id}>
                          {i.name}
                        </option>
                      ))}
                  </select>
                </label>
                {folders.hasNextPage && (
                  <button type="button" onClick={() => folders.fetchNextPage()}>
                    More folders
                  </button>
                )}
              </>
            )}
            {modal === "Delete forever" && (
              <p>
                Permanently delete the selection and all its versions? This
                cannot be undone.
              </p>
            )}
            {error && (
              <div className="error" role="alert">
                {error}
              </div>
            )}
            <button className="primary">
              {modal === "New folder" ? "Create folder" : modal}
            </button>
          </form>
        </Modal>
      )}
      {queue}
    </div>
  );
}

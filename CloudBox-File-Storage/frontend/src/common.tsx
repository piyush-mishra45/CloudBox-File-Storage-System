import {
  Cloud,
  Folder,
  FileText,
  Image,
  File,
  X,
  FileArchive,
} from "lucide-react";
import { useRef, useEffect, ReactNode } from "react";
import { Item } from "./api";
export function Logo() {
  return (
    <div className="brand">
      <Cloud size={35} fill="currentColor" strokeWidth={2.3} />
      CloudBox
    </div>
  );
}
export function Glyph({ i, size = 22 }: { i: Item; size?: number }) {
  if (i.kind === "folder")
    return (
      <Folder size={size} fill="#ffcd63" color="#efad28" strokeWidth={1.4} />
    );
  const [Icon, color] = i.mime?.startsWith("image")
    ? [Image, "#8056cf"]
    : i.mime === "application/pdf"
      ? [FileText, "#df554c"]
      : i.mime === "text/plain"
        ? [FileText, "#2672eb"]
        : i.name.endsWith("zip")
          ? [FileArchive, "#c57f14"]
          : [File, "#64748b"];
  return <Icon size={size} color={color} />;
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    el.querySelector("input")?.focus();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="flex justify-between items-center mb-5">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Art() {
  return (
    <div className="art" aria-hidden="true">
      <div className="paper">
        <span />
        <span />
        <span />
      </div>
      <div className="folderface">
        <Cloud size={62} fill="white" color="white" />
      </div>
    </div>
  );
}

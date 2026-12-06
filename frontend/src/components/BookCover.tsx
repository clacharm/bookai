import { useState } from "react";
import { coverUrl, type BookCard } from "../lib/api";

/** Couverture : vignette du livre, sinon couverture composée (couleur de la tranche + titre). */
export function BookCover({
  book,
  className = "",
}: {
  book: BookCard;
  className?: string;
}) {
  const [failed, setFailed] = useState(false);
  if (book.has_cover && !failed) {
    return (
      <img
        src={coverUrl(book)}
        alt={`Couverture de ${book.title}`}
        loading="lazy"
        onError={() => setFailed(true)}
        className={`object-cover bg-white ${className}`}
      />
    );
  }
  return (
    <div
      className={`flex flex-col justify-between p-3 text-white ${className}`}
      style={{ backgroundColor: book.color }}
    >
      <span className="text-sm font-semibold leading-tight">
        {book.volume_label && (
          <span className="block text-xs font-normal opacity-80">
            {book.volume_label}
          </span>
        )}
        {book.title}
      </span>
      <span className="text-xs opacity-80">{book.author}</span>
    </div>
  );
}

/** Tranche : dos coloré, titre à la verticale ; le survol est remonté au parent (aperçu agrandi). */
export function BookSpine({
  book,
  active,
  onClick,
  onHover,
}: {
  book: BookCard;
  active: boolean;
  onClick: () => void;
  onHover: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      onMouseEnter={onHover}
      onFocus={onHover}
      title={
        book.volume_label ? `${book.volume_label} — ${book.title}` : book.title
      }
      aria-label={book.title}
      className={`h-56 w-9 shrink-0 rounded-sm text-white shadow-md transition-transform ${
        active ? "-translate-y-3" : "hover:-translate-y-2"
      }`}
      style={{ backgroundColor: book.color }}
    >
      <span
        className="block truncate px-1 text-xs font-medium"
        style={{
          writingMode: "vertical-rl",
          maxHeight: "13rem",
          margin: "0.5rem auto",
        }}
      >
        {book.volume_label ? `${book.volume_label.replace(/^\D+/, "")} · ` : ""}
        {book.title}
      </span>
    </button>
  );
}

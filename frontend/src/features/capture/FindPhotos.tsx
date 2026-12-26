import { useId, type ReactElement } from "react";

import { ErrorText } from "../../components/ErrorText";
import { secondaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useDeleteFindImage, useUploadFindImage, type FoodFind } from "./api";
import { ACCEPTED_TYPES, prepareForUpload } from "./photo";

const MAX_PHOTOS = 4;

/** Thumbnails for a find, plus add/remove when the viewer's household owns it. */
export function FindPhotos({
  find,
  editable,
}: {
  find: FoodFind;
  editable: boolean;
}): ReactElement | null {
  const { householdId } = useHousehold();
  const upload = useUploadFindImage(householdId);
  const remove = useDeleteFindImage(householdId);
  const inputId = useId();
  if (!editable && find.images.length === 0) return null;
  return (
    <div className="mt-2">
      {find.images.length > 0 ? (
        <ul aria-label={`Photos of ${find.title}`} className="flex flex-wrap gap-2">
          {find.images.map((image, index) => (
            <li key={image.id} className="relative">
              <a href={image.url} target="_blank" rel="noreferrer">
                <img
                  src={image.url}
                  alt={`Photo ${String(index + 1)} of ${find.title}`}
                  width={image.width}
                  height={image.height}
                  loading="lazy"
                  className="size-20 rounded-lg border border-border object-cover"
                />
              </a>
              {editable ? (
                <button
                  type="button"
                  aria-label={`Remove photo ${String(index + 1)} of ${find.title}`}
                  disabled={remove.isPending}
                  onClick={() => {
                    remove.mutate({ findId: find.id, imageId: image.id });
                  }}
                  className="absolute -right-1 -top-1 flex size-6 items-center justify-center rounded-full border border-border bg-surface text-xs"
                >
                  ✕
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {editable && find.images.length < MAX_PHOTOS ? (
        <div className="mt-2">
          <label
            htmlFor={inputId}
            className={`${secondaryButton} inline-flex cursor-pointer items-center`}
          >
            {upload.isPending ? "Uploading…" : "Add photo"}
          </label>
          <input
            id={inputId}
            type="file"
            accept={ACCEPTED_TYPES}
            className="sr-only"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file)
                void prepareForUpload(file).then((photo) => {
                  upload.mutate({ findId: find.id, photo });
                });
            }}
          />
        </div>
      ) : null}
      <ErrorText error={upload.error ?? remove.error} />
    </div>
  );
}

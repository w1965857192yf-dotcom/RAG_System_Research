import { create } from "zustand";

import type { ReferenceItem } from "../types/api";

export type PreviewTarget = {
  documentId: string;
  pageNumber: number;
};

type FocusReferenceInput = {
  messageId: string;
  reference: ReferenceItem;
};

interface UiState {
  documentDrawerOpen: boolean;
  sessionSearch: string;
  focusedMessageId: string | null;
  selectedReferenceKey: string | null;
  previewTarget: PreviewTarget | null;
  openDocumentDrawer: () => void;
  closeDocumentDrawer: () => void;
  setSessionSearch: (value: string) => void;
  focusReference: (input: FocusReferenceInput) => void;
  resetPreview: () => void;
}

export const useUiStore = create<UiState>((set) => ({
  documentDrawerOpen: false,
  sessionSearch: "",
  focusedMessageId: null,
  selectedReferenceKey: null,
  previewTarget: null,
  openDocumentDrawer: () => set({ documentDrawerOpen: true }),
  closeDocumentDrawer: () => set({ documentDrawerOpen: false }),
  setSessionSearch: (value) => set({ sessionSearch: value }),
  focusReference: ({ messageId, reference }) =>
    set({
      focusedMessageId: messageId,
      selectedReferenceKey: reference.chunk_id,
      previewTarget: {
        documentId: reference.doc_id,
        pageNumber: reference.default_page,
      },
    }),
  resetPreview: () =>
    set({
      focusedMessageId: null,
      selectedReferenceKey: null,
      previewTarget: null,
    }),
}));

import { useWorkspaceController } from "./app/useWorkspaceController";
import { ChatWindow } from "./features/chat/components/ChatWindow";
import { DocumentManagerDrawer } from "./features/documents/components/DocumentManagerDrawer";
import { DocumentViewerDrawer } from "./features/preview/components/DocumentViewerDrawer";
import { SidebarSessionManager } from "./features/sessions/components/SidebarSessionManager";

export function App() {
  const controller = useWorkspaceController();

  return (
    <>
      <main className="grid min-h-screen grid-cols-1 gap-4 p-4 lg:h-screen lg:min-h-0 lg:grid-cols-[300px_minmax(0,1fr)]">
        <SidebarSessionManager
          sessions={controller.sessions.sessions}
          currentSessionId={controller.sessions.selectedSessionId}
          search={controller.sessions.sessionSearch}
          onSearchChange={controller.sessions.setSessionSearch}
          onCreate={() => void controller.sessions.handleCreateSession()}
          onSelect={controller.sessions.setSelectedSessionId}
          onRename={(session) => void controller.sessions.handleRenameSession(session)}
          onDelete={(session) => void controller.sessions.handleDeleteSession(session)}
          onTogglePin={(session) => void controller.sessions.handleTogglePin(session)}
          onClearHistory={() => void controller.sessions.handleClearSessions()}
          onOpenDocuments={controller.drawers.openDocumentDrawer}
        />

        <ChatWindow
          session={controller.sessions.currentSession}
          documents={controller.documents.documents}
          loading={controller.sessions.loading}
          sending={controller.chat.isSending}
          error={controller.chat.workspaceError}
          copiedMessageId={controller.chat.copiedMessageId}
          sessionSummary={controller.chat.sessionSummary}
          onSend={(question) => void controller.chat.handleSend(question)}
          onStop={controller.chat.handleStop}
          onOpenDocumentViewer={controller.preview.handleOpenDocumentViewer}
          onCopy={(messageId, content) => void controller.chat.handleCopy(messageId, content)}
          onSwitchDocument={(documentId) => void controller.documents.handleSwitchDocument(documentId)}
        />
      </main>

      <DocumentViewerDrawer
        open={controller.drawers.viewerOpen}
        sourceMessage={controller.preview.sourceMessage}
        activeReference={controller.preview.activeReference}
        activeReferenceKey={controller.preview.selectedReferenceKey}
        preview={controller.preview.previewData}
        loading={controller.preview.previewLoading}
        onClose={() => controller.drawers.setViewerOpen(false)}
        onSelectReference={controller.preview.handleOpenDocumentViewer}
      />

      <DocumentManagerDrawer
        open={controller.drawers.documentDrawerOpen}
        documents={controller.documents.documents}
        activeDocumentId={controller.documents.preferredDocument?.id ?? null}
        busyDocumentId={controller.documents.busyDocumentId}
        statusMessage={controller.chat.workspaceNotice}
        errorMessage={controller.documents.documentError}
        onClose={controller.drawers.closeDocumentDrawer}
        onUpload={controller.documents.handleUploadDocument}
        onActivate={controller.documents.handleSwitchDocument}
        onIngest={controller.documents.handleIngestDocument}
        onDelete={async (document) => {
          await controller.documents.handleDeleteDocument(document);
        }}
      />
    </>
  );
}

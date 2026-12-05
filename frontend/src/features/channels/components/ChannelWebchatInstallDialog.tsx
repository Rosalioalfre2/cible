"use client";

import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  TextField,
  Typography,
} from "@mui/material";
import { Copy } from "lucide-react";
import { notifySuccess } from "@/utils/notify";
import type { Channel } from "../types";

interface Props {
  channel: Channel | null;
  onClose: () => void;
}

export function ChannelWebchatInstallDialog({ channel, onClose }: Props) {
  if (!channel) return null;

  const api = new URL(channel.webhook_url).origin;
  const token = channel.webhook_url.match(/webchat\/([^/]+)\//)?.[1] ?? "";
  const snippet = `<script src="${window.location.origin}/webchat-widget.js" data-api="${api}" data-token="${token}" data-title="${channel.nombre}" async></script>`;
  const testUrl = `/webchat-test.html?api=${encodeURIComponent(api)}&token=${token}`;

  const copy = async () => {
    await navigator.clipboard.writeText(snippet);
    notifySuccess("Código copiado");
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Poner el chat en tu sitio web</DialogTitle>
      <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
        <Typography>
          Con esto aparece una burbuja de chat 💬 en la esquina de tu página. Cuando un visitante escribe, su mensaje llega a la
          Bandeja y tú le respondes desde ahí.
        </Typography>

        <Box component="ol" sx={{ m: 0, pl: 2.5, display: "flex", flexDirection: "column", gap: 1 }}>
          <li>
            <Typography>
              <b>Prueba primero.</b> Abre un chat de prueba, escribe un mensaje y revisa que llegue a la Bandeja.
            </Typography>
            <Button size="small" component="a" href={testUrl} target="_blank" sx={{ mt: 0.5 }}>
              Abrir chat de prueba
            </Button>
          </li>
          <li>
            <Typography>
              <b>Copia el código.</b>
            </Typography>
            <TextField
              value={snippet}
              multiline
              fullWidth
              size="small"
              slotProps={{ input: { readOnly: true, sx: { fontFamily: "monospace", fontSize: 12 } } }}
              sx={{ mt: 0.5 }}
            />
            <Button size="small" startIcon={<Copy size={14} />} onClick={copy} sx={{ mt: 0.5 }}>
              Copiar código
            </Button>
          </li>
          <li>
            <Typography>
              <b>Pégalo en tu sitio.</b> En WordPress: instala el plugin gratuito <i>WPCode</i> (o <i>Insert Headers and Footers</i>),
              ve a <i>Code Snippets → Header &amp; Footer</i>, pega el código en el cuadro <i>Footer</i> y guarda.
            </Typography>
          </li>
          <li>
            <Typography>
              <b>Abre tu sitio</b> (recarga con Ctrl+F5). La burbuja debe verse abajo a la derecha.
            </Typography>
          </li>
        </Box>

        <Alert severity="warning">
          Para que funcione en un sitio real, pídele a quien administra el servidor dos cosas: que el chat esté publicado en internet
          (no solo en tu computadora) y que la dirección de tu sitio esté autorizada en <code>DJANGO_CORS_ALLOWED_ORIGINS</code>. Si
          la burbuja aparece pero no envía mensajes, casi siempre es esto último.
        </Alert>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cerrar</Button>
      </DialogActions>
    </Dialog>
  );
}

"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Box,
  Button,
  CircularProgress,
  Collapse,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  TextField,
  Typography,
} from "@mui/material";
import { FileText, Mail } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import { fetchEmailTemplates, renderEmailTemplateApi } from "../api";

interface EmailReplyToolbarProps {
  conversationId: number;
  subject: string;
  cc: string;
  bcc: string;
  onSubjectChange: (value: string) => void;
  onCcChange: (value: string) => void;
  onBccChange: (value: string) => void;
  onTemplateApplied: (data: { templateId: number; subject: string; bodyText: string }) => void;
}

export function EmailReplyToolbar({
  conversationId,
  subject,
  cc,
  bcc,
  onSubjectChange,
  onCcChange,
  onBccChange,
  onTemplateApplied,
}: EmailReplyToolbarProps) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canViewEmail = hasPermission(PERMISOS.canales.correo.ver);
  const [showCopies, setShowCopies] = useState(false);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>("");
  const [applying, setApplying] = useState(false);

  const templatesQuery = useQuery({
    queryKey: ["channels", "email-templates", "active"],
    queryFn: () => fetchEmailTemplates({ activo: "true", page_size: 50 }),
    enabled: canViewEmail,
  });

  const templates = templatesQuery.data?.results ?? [];

  const handleSelectTemplate = async (rawId: string) => {
    setSelectedTemplateId(rawId);
    if (!rawId) return;
    const tplId = Number(rawId);
    setApplying(true);
    try {
      const rendered = await renderEmailTemplateApi(tplId, { conversacion_id: conversationId });
      onTemplateApplied({
        templateId: tplId,
        subject: subject || rendered.asunto,
        bodyText: rendered.cuerpo_texto,
      });
      notifySuccess("Plantilla de correo insertada con firma del área.");
    } catch (err) {
      notifyError(err, "No se pudo renderizar la plantilla de correo.");
    } finally {
      setApplying(false);
    }
  };

  return (
    <Box
      sx={{
        p: 1,
        borderRadius: 1.5,
        border: 1,
        borderColor: "divider",
        bgcolor: "action.hover",
        display: "flex",
        flexDirection: "column",
        gap: 1,
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, color: "#ea580c" }}>
          <Mail size={14} />
          <Typography variant="caption" sx={{ fontWeight: 700 }}>
            Respuesta por correo
          </Typography>
        </Box>

        <TextField
          size="small"
          label="Asunto"
          value={subject}
          onChange={(e) => onSubjectChange(e.target.value)}
          sx={{ flex: 1, minWidth: 200, bgcolor: "background.paper", borderRadius: 1 }}
        />

        {canViewEmail && templates.length > 0 && (
          <FormControl size="small" sx={{ minWidth: 185, bgcolor: "background.paper", borderRadius: 1 }}>
            <InputLabel>Plantilla de correo</InputLabel>
            <Select
              label="Plantilla de correo"
              value={selectedTemplateId}
              disabled={applying}
              onChange={(e) => handleSelectTemplate(String(e.target.value))}
              startAdornment={
                applying ? <CircularProgress size={13} sx={{ mr: 0.75 }} /> : <FileText size={13} style={{ marginRight: 6 }} />
              }
            >
              <MenuItem value="">Sin plantilla</MenuItem>
              {templates.map((tpl) => (
                <MenuItem key={tpl.id} value={String(tpl.id)}>
                  {tpl.nombre}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        )}

        <Button size="small" onClick={() => setShowCopies((v) => !v)}>
          {showCopies ? "Ocultar CC/BCC" : "CC / BCC"}
        </Button>
      </Box>

      <Collapse in={showCopies}>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, gap: 1 }}>
          <TextField
            size="small"
            label="CC (separados por coma)"
            placeholder="aliado@ong.org, coordinacion@ong.org"
            value={cc}
            onChange={(e) => onCcChange(e.target.value)}
            sx={{ bgcolor: "background.paper", borderRadius: 1 }}
          />
          <TextField
            size="small"
            label="BCC (copia oculta)"
            placeholder="archivo@ong.org"
            value={bcc}
            onChange={(e) => onBccChange(e.target.value)}
            sx={{ bgcolor: "background.paper", borderRadius: 1 }}
          />
        </Box>
      </Collapse>
    </Box>
  );
}

"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { downloadImportTemplate, importContactsFile } from "../api";
import type { ContactImportResult } from "../types";

interface ImportContactsDialogProps {
  open: boolean;
  onClose: () => void;
}

export function ImportContactsDialog({ open, onClose }: ImportContactsDialogProps) {
  const queryClient = useQueryClient();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [updateExisting, setUpdateExisting] = useState(true);
  const [result, setResult] = useState<ContactImportResult | null>(null);
  const [downloadingTpl, setDownloadingTpl] = useState(false);

  const importMutation = useMutation({
    mutationFn: () => {
      if (!selectedFile) throw { detail: "Selecciona un archivo .xlsx o .csv." };
      return importContactsFile(selectedFile, updateExisting);
    },
    onSuccess: (res) => {
      setResult(res);
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(
        `Importación completada: ${res.creados} creados, ${res.actualizados} actualizados.`,
      );
    },
    onError: (err) => notifyError(err, "Error al importar contactos."),
  });

  const handleTemplate = async (fmt: "xlsx" | "csv") => {
    setDownloadingTpl(true);
    try {
      await downloadImportTemplate(fmt);
    } catch (err) {
      notifyError(err, "No se pudo descargar la plantilla.");
    } finally {
      setDownloadingTpl(false);
    }
  };

  const handleClose = () => {
    setSelectedFile(null);
    setResult(null);
    onClose();
  };

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="md">
      <DialogTitle sx={{ fontWeight: 750 }}>Importar Contactos (Excel / CSV)</DialogTitle>
      <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Alert severity="info">
          La plantilla incluye automáticamente todos los campos base, etiquetas, organización
          aliada, Habeas Data y tus <strong>campos dinámicos activos</strong> configurados en base
          de datos.
        </Alert>

        <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            1. Descargar plantilla:
          </Typography>
          <Button
            size="small"
            variant="outlined"
            startIcon={<Download size={15} />}
            onClick={() => handleTemplate("xlsx")}
            disabled={downloadingTpl}
          >
            Plantilla Excel (.xlsx)
          </Button>
          <Button
            size="small"
            variant="outlined"
            startIcon={<Download size={15} />}
            onClick={() => handleTemplate("csv")}
            disabled={downloadingTpl}
          >
            Plantilla CSV
          </Button>
        </Box>

        <Box
          sx={{
            border: "2px dashed",
            borderColor: selectedFile ? "primary.main" : "divider",
            borderRadius: 2,
            p: 3,
            textAlign: "center",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 1.25,
          }}
        >
          <FileSpreadsheet size={32} />
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            {selectedFile ? selectedFile.name : "2. Selecciona tu archivo .xlsx o .csv"}
          </Typography>
          <Button component="label" variant="outlined" size="small" startIcon={<Upload size={15} />}>
            Elegir archivo
            <input
              type="file"
              hidden
              accept=".xlsx,.xlsm,.csv"
              onChange={(e) => {
                const file = e.target.files?.[0] ?? null;
                setSelectedFile(file);
                setResult(null);
              }}
            />
          </Button>
        </Box>

        <FormControlLabel
          control={
            <Checkbox
              checked={updateExisting}
              onChange={(e) => setUpdateExisting(e.target.checked)}
            />
          }
          label="Actualizar contactos existentes (coincidencia por correo, teléfono o WhatsApp ID)"
        />

        {result && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
            <Alert severity={result.errores.length > 0 ? "warning" : "success"}>
              <strong>Resultado:</strong> {result.creados} creados · {result.actualizados}{" "}
              actualizados · {result.omitidos} omitidos · {result.errores.length} filas con error
            </Alert>
            {result.errores.length > 0 && (
              <Box sx={{ maxHeight: 220, overflowY: "auto", border: 1, borderColor: "divider", borderRadius: 1 }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Fila</TableCell>
                      <TableCell>Detalle</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {result.errores.map((err, i) => (
                      <TableRow key={i}>
                        <TableCell>{String(err.fila ?? "—")}</TableCell>
                        <TableCell>{String(err.detalle ?? "")}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Box>
            )}
          </Box>
        )}
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button onClick={handleClose} disabled={importMutation.isPending}>
          Cerrar
        </Button>
        <Button
          variant="contained"
          startIcon={<Upload size={16} />}
          disabled={!selectedFile || importMutation.isPending}
          onClick={() => importMutation.mutate()}
        >
          {importMutation.isPending ? "Importando..." : "Ejecutar importación"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

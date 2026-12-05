"use client";

import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  IconButton,
  InputAdornment,
  InputLabel,
  List,
  ListItem,
  ListItemText,
  MenuItem,
  Select,
  Switch,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Pencil, Plus, Save, Search, Trash2, Zap } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createQuickReply, deleteQuickReply, updateQuickReply } from "../api";
import { quickReplySchema, type QuickReplyFormValues } from "../schemas";
import type { DepartmentItem, QuickReply } from "../types";

interface QuickRepliesDialogProps {
  open: boolean;
  quickReplies: QuickReply[];
  departments: DepartmentItem[];
  onClose: () => void;
  onSelectReply?: (reply: QuickReply) => void;
}

export function QuickRepliesDialog({
  open,
  quickReplies,
  departments,
  onClose,
  onSelectReply,
}: QuickRepliesDialogProps) {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canManage = hasPermission("inbox:respuesta_rapida:gestionar");

  const [search, setSearch] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<QuickReply | null>(null);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<QuickReplyFormValues>({
    resolver: zodResolver(quickReplySchema),
    defaultValues: {
      atajo: "",
      titulo: "",
      contenido: "",
      categoria: "",
      departamento: null,
      activo: true,
    },
  });

  const openCreate = () => {
    setEditing(null);
    reset({
      atajo: "",
      titulo: "",
      contenido: "",
      categoria: "",
      departamento: null,
      activo: true,
    });
    setEditorOpen(true);
  };

  const openEdit = (item: QuickReply) => {
    setEditing(item);
    reset({
      atajo: item.atajo,
      titulo: item.titulo,
      contenido: item.contenido,
      categoria: item.categoria ?? "",
      departamento: item.departamento ?? null,
      activo: item.activo ?? true,
    });
    setEditorOpen(true);
  };

  const saveMutation = useMutation({
    mutationFn: async (values: QuickReplyFormValues) => {
      if (editing) {
        return updateQuickReply(editing.id, values);
      }
      return createQuickReply(values);
    },
    onSuccess: () => {
      notifySuccess(editing ? "Respuesta rápida actualizada." : "Respuesta rápida creada.");
      queryClient.invalidateQueries({ queryKey: ["inbox", "respuestas-rapidas"] });
      setEditorOpen(false);
    },
    onError: (err) => notifyError(err, "No se pudo guardar la respuesta rápida."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteQuickReply(id),
    onSuccess: () => {
      notifySuccess("Respuesta rápida eliminada.");
      queryClient.invalidateQueries({ queryKey: ["inbox", "respuestas-rapidas"] });
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la respuesta rápida."),
  });

  const filtered = quickReplies.filter((qr) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      qr.atajo.toLowerCase().includes(q) ||
      qr.titulo.toLowerCase().includes(q) ||
      qr.contenido.toLowerCase().includes(q) ||
      (qr.categoria || "").toLowerCase().includes(q)
    );
  });

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Zap size={20} />
          <span>Respuestas rápidas (/atajos)</span>
        </Box>
        {canManage && !editorOpen && (
          <Button size="small" variant="contained" startIcon={<Plus size={15} />} onClick={openCreate}>
            Nueva respuesta
          </Button>
        )}
      </DialogTitle>

      <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {editorOpen ? (
          <Box
            component="form"
            onSubmit={handleSubmit((v) => saveMutation.mutate(v))}
            sx={{ display: "flex", flexDirection: "column", gap: 2 }}
          >
            <Alert severity="info">
              Variables disponibles: <code>{"{{contacto_nombre}}"}</code>,{" "}
              <code>{"{{asesor_nombre}}"}</code> y <code>{"{{organizacion}}"}</code>.
            </Alert>

            <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 2fr" }, gap: 2 }}>
              <Controller
                name="atajo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Atajo"
                    size="small"
                    required
                    placeholder="saludo"
                    slotProps={{
                      input: {
                        startAdornment: <InputAdornment position="start">/</InputAdornment>,
                      },
                    }}
                    error={Boolean(errors.atajo)}
                    helperText={errors.atajo?.message}
                  />
                )}
              />
              <Controller
                name="titulo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Título descriptivo"
                    size="small"
                    required
                    placeholder="Saludo inicial de atención"
                    error={Boolean(errors.titulo)}
                    helperText={errors.titulo?.message}
                  />
                )}
              />
            </Box>

            <Controller
              name="contenido"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Contenido del mensaje"
                  multiline
                  rows={4}
                  required
                  placeholder="Hola {{contacto_nombre}}, te saluda {{asesor_nombre}} de {{organizacion}}. ¿En qué podemos apoyarte hoy?"
                  error={Boolean(errors.contenido)}
                  helperText={errors.contenido?.message}
                />
              )}
            />

            <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr auto" }, gap: 2, alignItems: "center" }}>
              <Controller
                name="categoria"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Categoría (opcional)" size="small" placeholder="General" />
                )}
              />
              <Controller
                name="departamento"
                control={control}
                render={({ field }) => (
                  <FormControl size="small" fullWidth>
                    <InputLabel>Área</InputLabel>
                    <Select
                      label="Área"
                      value={field.value ?? ""}
                      onChange={(e) => {
                        const val = String(e.target.value);
                        field.onChange(val === "" ? null : Number(val));
                      }}
                    >
                      <MenuItem value="">Todas las áreas</MenuItem>
                      {departments.map((d) => (
                        <MenuItem key={d.id} value={d.id}>
                          {d.nombre}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
              <Controller
                name="activo"
                control={control}
                render={({ field }) => (
                  <FormControlLabel
                    control={<Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                    label="Activa"
                  />
                )}
              />
            </Box>

            <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1 }}>
              <Button onClick={() => setEditorOpen(false)} disabled={saveMutation.isPending}>
                Volver al listado
              </Button>
              <Button
                type="submit"
                variant="contained"
                disabled={saveMutation.isPending}
                startIcon={saveMutation.isPending ? <CircularProgress size={15} color="inherit" /> : <Save size={15} />}
              >
                {editing ? "Actualizar" : "Guardar"}
              </Button>
            </Box>
          </Box>
        ) : (
          <>
            <TextField
              size="small"
              fullWidth
              placeholder="Buscar por /atajo, título o contenido..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              slotProps={{
                input: {
                  startAdornment: (
                    <InputAdornment position="start">
                      <Search size={15} />
                    </InputAdornment>
                  ),
                },
              }}
            />

            {filtered.length === 0 ? (
              <Box sx={{ py: 4, textAlign: "center" }}>
                <Typography color="text.secondary">
                  No se encontraron respuestas rápidas.
                </Typography>
              </Box>
            ) : (
              <List dense disablePadding>
                {filtered.map((item, idx) => (
                  <Box key={item.id}>
                    {idx > 0 && <Divider />}
                    <ListItem
                      sx={{ py: 1.25, px: 1, alignItems: "flex-start" }}
                      secondaryAction={
                        <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                          {onSelectReply && item.activo !== false && (
                            <Button
                              size="small"
                              variant="outlined"
                              onClick={() => {
                                onSelectReply(item);
                                onClose();
                              }}
                            >
                              Insertar
                            </Button>
                          )}
                          {canManage && (
                            <>
                              <Tooltip title="Editar">
                                <IconButton size="small" onClick={() => openEdit(item)}>
                                  <Pencil size={15} />
                                </IconButton>
                              </Tooltip>
                              <Tooltip title="Eliminar">
                                <IconButton
                                  size="small"
                                  color="error"
                                  disabled={deleteMutation.isPending}
                                  onClick={() => deleteMutation.mutate(item.id)}
                                >
                                  <Trash2 size={15} />
                                </IconButton>
                              </Tooltip>
                            </>
                          )}
                        </Box>
                      }
                    >
                      <ListItemText
                        primary={
                          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", pr: 16 }}>
                            <Chip
                              size="small"
                              color="primary"
                              variant="outlined"
                              label={`/${item.atajo}`}
                              sx={{ fontFamily: "monospace", fontWeight: 700 }}
                            />
                            <Typography variant="body2" sx={{ fontWeight: 700 }}>
                              {item.titulo}
                            </Typography>
                            {item.categoria && <Chip size="small" label={item.categoria} />}
                            {item.activo === false && <Chip size="small" label="Inactiva" />}
                          </Box>
                        }
                        secondary={
                          <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5, pr: 16 }}>
                            {item.contenido}
                          </Typography>
                        }
                      />
                    </ListItem>
                  </Box>
                ))}
              </List>
            )}
          </>
        )}
      </DialogContent>

      <DialogActions sx={{ px: 3, py: 1.5 }}>
        <Button onClick={onClose}>Cerrar</Button>
      </DialogActions>
    </Dialog>
  );
}

"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid,
  IconButton,
  Skeleton,
  TextField,
  Typography,
} from "@mui/material";
import { Building2, Pencil, Plus, Trash2 } from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";

type DepItem = components["schemas"]["Department"];

export default function AreasPage() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<DepItem | null>(null);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({ nombre: "", descripcion: "", color: "#0d9488" });

  const { data: depsPage, isLoading } = useQuery({
    queryKey: ["core", "departamentos"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/departamentos/");
      if (error || !data) throw error;
      return data;
    },
  });

  const openCreate = () => {
    setEditing(null);
    setForm({ nombre: "", descripcion: "", color: "#0d9488" });
    setModalOpen(true);
  };

  const openEdit = (d: DepItem) => {
    setEditing(d);
    setForm({ nombre: d.nombre, descripcion: d.descripcion || "", color: d.color || "#0d9488" });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editing) {
        const { error } = await apiClient.PATCH("/api/core/departamentos/{id}/", {
          params: { path: { id: editing.id } },
          body: form,
        });
        if (error) throw error;
        notifySuccess("Área actualizada.");
      } else {
        const { error } = await apiClient.POST("/api/core/departamentos/", { body: form });
        if (error) throw error;
        notifySuccess("Área creada.");
      }
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["core", "departamentos"] });
    } catch (err) {
      notifyError(err, "No se pudo guardar el área.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      const { error } = await apiClient.DELETE("/api/core/departamentos/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
      notifySuccess("Área eliminada.");
      queryClient.invalidateQueries({ queryKey: ["core", "departamentos"] });
    } catch (err) {
      notifyError(err, "No se pudo eliminar el área.");
    }
  };

  return (
    <PermissionGuard permission={PERMISOS.core.departamento.ver}>
      <Box sx={{ maxWidth: 1100, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <Building2 size={24} />
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Áreas y Equipos de Comunicación
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Organiza los equipos para asignar y derivar conversaciones en la bandeja omnicanal.
              </Typography>
            </Box>
          </Box>
          {hasPermission(PERMISOS.core.departamento.crear) && (
            <Button variant="contained" startIcon={<Plus size={16} />} onClick={openCreate}>
              Nueva área
            </Button>
          )}
        </Box>

        {isLoading ? (
          <Skeleton variant="rounded" height={200} />
        ) : (
          <Grid container spacing={2}>
            {(depsPage?.results || []).map((d) => (
              <Grid size={{ xs: 12, sm: 6, md: 4 }} key={d.id}>
                <Card variant="outlined" sx={{ borderTop: 3, borderTopColor: d.color || "primary.main" }}>
                  <CardContent sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
                    <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                        {d.nombre}
                      </Typography>
                      <Box>
                        {hasPermission(PERMISOS.core.departamento.editar) && (
                          <IconButton size="small" onClick={() => openEdit(d)}>
                            <Pencil size={15} />
                          </IconButton>
                        )}
                        {hasPermission(PERMISOS.core.departamento.eliminar) && (
                          <IconButton size="small" color="error" onClick={() => handleDelete(d.id)}>
                            <Trash2 size={15} />
                          </IconButton>
                        )}
                      </Box>
                    </Box>
                    <Typography variant="body2" color="text.secondary">
                      {d.descripcion || "Sin descripción"}
                    </Typography>
                    <Box>
                      <Chip size="small" label={`${d.usuarios_count} integrantes`} />
                    </Box>
                  </CardContent>
                </Card>
              </Grid>
            ))}
          </Grid>
        )}

        <Dialog open={modalOpen} onClose={() => setModalOpen(false)} maxWidth="xs" fullWidth>
          <Box component="form" onSubmit={handleSave}>
            <DialogTitle>{editing ? "Editar área" : "Nueva área"}</DialogTitle>
            <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
              <TextField
                label="Nombre del área"
                required
                fullWidth
                value={form.nombre}
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
              />
              <TextField
                label="Descripción"
                fullWidth
                multiline
                rows={2}
                value={form.descripcion}
                onChange={(e) => setForm({ ...form, descripcion: e.target.value })}
              />
              <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
                <input
                  type="color"
                  value={form.color}
                  onChange={(e) => setForm({ ...form, color: e.target.value })}
                  style={{ width: 42, height: 38, border: "none", background: "transparent" }}
                />
                <TextField
                  label="Color identificador"
                  size="small"
                  fullWidth
                  value={form.color}
                  onChange={(e) => setForm({ ...form, color: e.target.value })}
                />
              </Box>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setModalOpen(false)}>Cancelar</Button>
              <Button type="submit" variant="contained" disabled={saving}>
                {saving ? "Guardando..." : "Guardar"}
              </Button>
            </DialogActions>
          </Box>
        </Dialog>
      </Box>
    </PermissionGuard>
  );
}

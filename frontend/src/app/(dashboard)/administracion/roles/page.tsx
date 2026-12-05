"use client";

import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  Grid,
  IconButton,
  Skeleton,
  TextField,
  Typography,
} from "@mui/material";
import { Pencil, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";

type RoleItem = components["schemas"]["Role"];
type PermItem = components["schemas"]["PermissionCode"];

export default function RolesPage() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<RoleItem | null>(null);
  const [saving, setSaving] = useState(false);
  const [nombre, setNombre] = useState("");
  const [descripcion, setDescripcion] = useState("");
  const [selectedPerms, setSelectedPerms] = useState<string[]>([]);

  const { data: rolesPage, isLoading } = useQuery({
    queryKey: ["core", "roles"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/roles/");
      if (error || !data) throw error;
      return data;
    },
  });

  const { data: catalog } = useQuery({
    queryKey: ["core", "permisos"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/permisos/");
      if (error || !data) throw error;
      return data;
    },
  });

  const groupedPerms = useMemo(() => {
    const map: Record<string, PermItem[]> = {};
    for (const p of catalog || []) {
      if (!map[p.modulo]) map[p.modulo] = [];
      map[p.modulo].push(p);
    }
    return map;
  }, [catalog]);

  const openCreate = () => {
    setEditing(null);
    setNombre("");
    setDescripcion("");
    setSelectedPerms([]);
    setModalOpen(true);
  };

  const openEdit = (r: RoleItem) => {
    setEditing(r);
    setNombre(r.nombre);
    setDescripcion(r.descripcion || "");
    setSelectedPerms(r.permisos_codigos || []);
    setModalOpen(true);
  };

  const togglePerm = (code: string) => {
    setSelectedPerms((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code],
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const body = { nombre, descripcion, permisos_codigos: selectedPerms };
      if (editing) {
        const { error } = await apiClient.PATCH("/api/core/roles/{id}/", {
          params: { path: { id: editing.id } },
          body,
        });
        if (error) throw error;
        notifySuccess("Rol actualizado.");
      } else {
        const { error } = await apiClient.POST("/api/core/roles/", { body });
        if (error) throw error;
        notifySuccess("Rol creado.");
      }
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["core", "roles"] });
    } catch (err) {
      notifyError(err, "No se pudo guardar el rol.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      const { error } = await apiClient.DELETE("/api/core/roles/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
      notifySuccess("Rol eliminado.");
      queryClient.invalidateQueries({ queryKey: ["core", "roles"] });
    } catch (err) {
      notifyError(err, "No se pudo eliminar el rol.");
    }
  };

  return (
    <PermissionGuard permission={PERMISOS.core.rol.ver}>
      <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <ShieldCheck size={24} />
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Roles y Permisos
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Control de acceso granular leído directamente desde el catálogo en PostgreSQL.
              </Typography>
            </Box>
          </Box>
          {hasPermission(PERMISOS.core.rol.crear) && (
            <Button variant="contained" startIcon={<Plus size={16} />} onClick={openCreate}>
              Nuevo rol
            </Button>
          )}
        </Box>

        {isLoading ? (
          <Skeleton variant="rounded" height={240} />
        ) : (
          <Grid container spacing={2}>
            {(rolesPage?.results || []).map((r) => (
              <Grid size={{ xs: 12, md: 6 }} key={r.id}>
                <Card variant="outlined" sx={{ height: "100%" }}>
                  <CardContent sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
                    <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                        <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                          {r.nombre}
                        </Typography>
                        {r.es_sistema && <Chip size="small" label="Base" variant="outlined" />}
                      </Box>
                      <Box>
                        {hasPermission(PERMISOS.core.rol.editar) && (
                          <IconButton size="small" onClick={() => openEdit(r)}>
                            <Pencil size={15} />
                          </IconButton>
                        )}
                        {hasPermission(PERMISOS.core.rol.eliminar) && !r.es_sistema && (
                          <IconButton size="small" color="error" onClick={() => handleDelete(r.id)}>
                            <Trash2 size={15} />
                          </IconButton>
                        )}
                      </Box>
                    </Box>
                    <Typography variant="body2" color="text.secondary">
                      {r.descripcion || "Sin descripción"}
                    </Typography>
                    <Box sx={{ display: "flex", gap: 1 }}>
                      <Chip size="small" color="primary" variant="outlined" label={`${r.permisos_codigos?.length || 0} permisos`} />
                      <Chip size="small" label={`${r.usuarios_count} usuarios`} />
                    </Box>
                  </CardContent>
                </Card>
              </Grid>
            ))}
          </Grid>
        )}

        <Dialog open={modalOpen} onClose={() => setModalOpen(false)} maxWidth="md" fullWidth>
          <Box component="form" onSubmit={handleSave}>
            <DialogTitle>{editing ? `Editar rol: ${editing.nombre}` : "Crear nuevo rol"}</DialogTitle>
            <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
              <TextField
                label="Nombre del rol"
                required
                fullWidth
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
              />
              <TextField
                label="Descripción"
                fullWidth
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
              <Divider />
              <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                Permisos asignados ({selectedPerms.length})
              </Typography>
              <Box sx={{ maxHeight: 360, overflowY: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
                {Object.entries(groupedPerms).map(([modulo, perms]) => (
                  <Box key={modulo} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 2 }}>
                    <Typography variant="caption" sx={{ fontWeight: 800,  textTransform: "uppercase" }}>
                      Módulo: {modulo}
                    </Typography>
                    <Grid container spacing={0.5} sx={{ mt: 0.5 }}>
                      {perms.map((p) => (
                        <Grid size={{ xs: 12, sm: 6 }} key={p.codigo}>
                          <FormControlLabel
                            control={
                              <Checkbox
                                size="small"
                                checked={selectedPerms.includes(p.codigo)}
                                onChange={() => togglePerm(p.codigo)}
                              />
                            }
                            label={
                              <Box>
                                <Typography variant="body2" sx={{ fontWeight: 600, fontSize: 12.5 }}>
                                  {p.codigo}
                                </Typography>
                                <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                                  {p.descripcion}
                                </Typography>
                              </Box>
                            }
                          />
                        </Grid>
                      ))}
                    </Grid>
                  </Box>
                ))}
              </Box>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setModalOpen(false)}>Cancelar</Button>
              <Button type="submit" variant="contained" disabled={saving}>
                {saving ? "Guardando..." : "Guardar rol"}
              </Button>
            </DialogActions>
          </Box>
        </Dialog>
      </Box>
    </PermissionGuard>
  );
}

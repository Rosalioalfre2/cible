"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Skeleton,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Pencil, Plus, ShieldCheck, Unlock, UserX, Users } from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { components } from "@/types/crm.api";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";

type UserItem = components["schemas"]["User"];

export default function UsuariosPage() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const currentUser = useAuthStore((s) => s.user);
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<UserItem | null>(null);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    email: "",
    nombre_completo: "",
    password: "",
    rol: "" as string | number,
    departamentos_ids: [] as number[],
    telefono: "",
    firma_chat: "",
    is_active: true,
    requiere_2fa: false,
  });

  const { data: usersPage, isLoading } = useQuery({
    queryKey: ["core", "usuarios", search],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/usuarios/");
      if (error || !data) throw error;
      return data;
    },
  });

  const { data: rolesPage } = useQuery({
    queryKey: ["core", "roles"],
    queryFn: async () => {
      const { data } = await apiClient.GET("/api/core/roles/");
      return data;
    },
  });

  const { data: depsPage } = useQuery({
    queryKey: ["core", "departamentos"],
    queryFn: async () => {
      const { data } = await apiClient.GET("/api/core/departamentos/");
      return data;
    },
  });

  const openCreate = () => {
    setEditing(null);
    setForm({
      email: "",
      nombre_completo: "",
      password: "",
      rol: "",
      departamentos_ids: [],
      telefono: "",
      firma_chat: "",
      is_active: true,
      requiere_2fa: false,
    });
    setModalOpen(true);
  };

  const openEdit = (u: UserItem) => {
    setEditing(u);
    setForm({
      email: u.email,
      nombre_completo: u.nombre_completo || "",
      password: "",
      rol: u.rol ?? "",
      departamentos_ids: (u.departamentos_detalle || []).map((d) => d.id),
      telefono: u.telefono || "",
      firma_chat: u.firma_chat || "",
      is_active: u.is_active ?? true,
      requiere_2fa: u.requiere_2fa ?? false,
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        email: form.email,
        nombre_completo: form.nombre_completo,
        rol: form.rol === "" ? null : Number(form.rol),
        departamentos_ids: form.departamentos_ids,
        telefono: form.telefono,
        firma_chat: form.firma_chat,
        is_active: form.is_active,
        requiere_2fa: form.requiere_2fa,
        ...(form.password ? { password: form.password } : {}),
      };
      if (editing) {
        const { error } = await apiClient.PATCH("/api/core/usuarios/{id}/", {
          params: { path: { id: editing.id } },
          body: payload,
        });
        if (error) throw error;
        notifySuccess("Usuario actualizado.");
      } else {
        const { error } = await apiClient.POST("/api/core/usuarios/", {
          body: payload,
        });
        if (error) throw error;
        notifySuccess("Usuario creado correctamente.");
      }
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["core", "usuarios"] });
    } catch (err) {
      notifyError(err, "No se pudo guardar el usuario.");
    } finally {
      setSaving(false);
    }
  };

  const handleUnlock = async (id: number) => {
    try {
      const { error } = await apiClient.POST("/api/core/usuarios/{id}/desbloquear/", {
        params: { path: { id } },
      });
      if (error) throw error;
      notifySuccess("Usuario desbloqueado.");
    } catch (err) {
      notifyError(err, "No se pudo desbloquear el usuario.");
    }
  };

  const handleDeactivate = async (id: number) => {
    try {
      const { error } = await apiClient.DELETE("/api/core/usuarios/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
      notifySuccess("Usuario desactivado y sesiones revocadas.");
      queryClient.invalidateQueries({ queryKey: ["core", "usuarios"] });
    } catch (err) {
      notifyError(err, "No se pudo desactivar el usuario.");
    }
  };

  const filtered = (usersPage?.results || []).filter((u) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      u.email.toLowerCase().includes(q) ||
      (u.nombre_completo || "").toLowerCase().includes(q)
    );
  });

  const toggleDep = (id: number) => {
    setForm((prev) => ({
      ...prev,
      departamentos_ids: prev.departamentos_ids.includes(id)
        ? prev.departamentos_ids.filter((x) => x !== id)
        : [...prev.departamentos_ids, id],
    }));
  };

  return (
    <PermissionGuard permission={PERMISOS.core.usuario.ver}>
      <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <Users size={24} />
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Usuarios del Equipo
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Gestiona cuentas, roles de acceso, áreas asignadas y estado de 2FA.
              </Typography>
            </Box>
          </Box>

          <Box sx={{ display: "flex", gap: 1.5, alignItems: "center" }}>
            <TextField
              size="small"
              placeholder="Buscar por nombre o correo..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {hasPermission(PERMISOS.core.usuario.crear) && (
              <Button variant="contained" startIcon={<Plus size={16} />} onClick={openCreate}>
                Nuevo usuario
              </Button>
            )}
          </Box>
        </Box>

        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Usuario</TableCell>
                <TableCell>Rol</TableCell>
                <TableCell>Áreas</TableCell>
                <TableCell>2FA</TableCell>
                <TableCell>Estado</TableCell>
                <TableCell>Último acceso</TableCell>
                <TableCell align="right">Acciones</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={7}>
                      <Skeleton height={34} />
                    </TableCell>
                  </TableRow>
                ))
              ) : filtered.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} align="center" sx={{ py: 4 }}>
                    <Typography color="text.secondary">No se encontraron usuarios.</Typography>
                  </TableCell>
                </TableRow>
              ) : (
                filtered.map((u) => (
                  <TableRow key={u.id} hover>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 700 }}>
                        {u.nombre_completo || "Sin nombre"}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {u.email}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      <Chip size="small" label={u.rol_nombre || "Sin rol"} variant="outlined" />
                    </TableCell>
                    <TableCell>
                      <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
                        {(u.departamentos_detalle || []).map((d) => (
                          <Chip key={d.id} size="small" label={d.nombre} sx={{ height: 22, fontSize: 11 }} />
                        ))}
                      </Box>
                    </TableCell>
                    <TableCell>
                      {u.tiene_2fa_activo ? (
                        <Chip size="small" color="success" icon={<ShieldCheck size={13} />} label="Activo" />
                      ) : (
                        <Chip size="small" variant="outlined" label="No" />
                      )}
                    </TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        color={u.is_active ? "success" : "default"}
                        label={u.is_active ? "Activo" : "Inactivo"}
                      />
                    </TableCell>
                    <TableCell>{formatDateTime(u.last_login)}</TableCell>
                    <TableCell align="right">
                      {hasPermission(PERMISOS.core.usuario.editar) && (
                        <>
                          <Tooltip title="Editar">
                            <IconButton size="small" onClick={() => openEdit(u)}>
                              <Pencil size={15} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Desbloquear intentos fallidos">
                            <IconButton size="small" onClick={() => handleUnlock(u.id)}>
                              <Unlock size={15} />
                            </IconButton>
                          </Tooltip>
                        </>
                      )}
                      {hasPermission(PERMISOS.core.usuario.eliminar) && u.id !== currentUser?.id && u.is_active && (
                        <Tooltip title="Desactivar usuario">
                          <IconButton size="small" color="error" onClick={() => handleDeactivate(u.id)}>
                            <UserX size={15} />
                          </IconButton>
                        </Tooltip>
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>

        <Dialog open={modalOpen} onClose={() => setModalOpen(false)} maxWidth="sm" fullWidth>
          <Box component="form" onSubmit={handleSave}>
            <DialogTitle>{editing ? "Editar usuario" : "Nuevo usuario"}</DialogTitle>
            <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
              <TextField
                label="Nombre completo"
                required
                fullWidth
                value={form.nombre_completo}
                onChange={(e) => setForm({ ...form, nombre_completo: e.target.value })}
              />
              <TextField
                label="Correo electrónico"
                type="email"
                required
                fullWidth
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
              <TextField
                label={editing ? "Nueva contraseña (dejar vacío para no cambiar)" : "Contraseña temporal"}
                type="password"
                required={!editing}
                fullWidth
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
              <FormControl fullWidth size="small">
                <InputLabel>Rol</InputLabel>
                <Select
                  label="Rol"
                  value={form.rol}
                  onChange={(e) => setForm({ ...form, rol: e.target.value })}
                >
                  <MenuItem value="">Sin rol</MenuItem>
                  {(rolesPage?.results || []).map((r) => (
                    <MenuItem key={r.id} value={r.id}>
                      {r.nombre}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                  Áreas asignadas
                </Typography>
                <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 0.5 }}>
                  {(depsPage?.results || []).map((d) => (
                    <FormControlLabel
                      key={d.id}
                      control={
                        <Checkbox
                          size="small"
                          checked={form.departamentos_ids.includes(d.id)}
                          onChange={() => toggleDep(d.id)}
                        />
                      }
                      label={d.nombre}
                    />
                  ))}
                </Box>
              </Box>

              <TextField
                label="Firma en mensajes de chat (opcional)"
                size="small"
                fullWidth
                value={form.firma_chat}
                onChange={(e) => setForm({ ...form, firma_chat: e.target.value })}
              />

              <FormControlLabel
                control={
                  <Switch
                    checked={form.is_active}
                    onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                  />
                }
                label="Cuenta activa"
              />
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

"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Divider,
  Grid,
  Skeleton,
  TextField,
  Typography,
} from "@mui/material";
import { Palette, Save, Trash2, Upload } from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { apiClient, apiRequestFormData } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";

type OrganizationData = components["schemas"]["Organization"];

export default function MarcaConfigPage() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const setBranding = useAuthStore((s) => s.setBranding);
  const canEdit = hasPermission(PERMISOS.core.marca.editar);

  const { data: org, isLoading } = useQuery({
    queryKey: ["core", "organizacion"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/organizacion/");
      if (error || !data) throw error;
      return data;
    },
  });

  const [form, setForm] = useState({
    nombre: "",
    nombre_corto: "",
    eslogan: "",
    descripcion: "",
    color_primario: "#0d9488",
    color_secundario: "#2563eb",
    zona_horaria: "America/El_Salvador",
    sitio_web: "",
    correo_contacto: "",
    telefono_contacto: "",
    direccion: "",
    politica_privacidad_url: "",
  });

  const [logoClaroFile, setLogoClaroFile] = useState<File | null>(null);
  const [logoOscuroFile, setLogoOscuroFile] = useState<File | null>(null);
  const [faviconFile, setFaviconFile] = useState<File | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!org) return;
    setForm({
      nombre: org.nombre || "",
      nombre_corto: org.nombre_corto || "",
      eslogan: org.eslogan || "",
      descripcion: org.descripcion || "",
      color_primario: org.color_primario || "#0d9488",
      color_secundario: org.color_secundario || "#2563eb",
      zona_horaria: org.zona_horaria || "America/El_Salvador",
      sitio_web: org.sitio_web || "",
      correo_contacto: org.correo_contacto || "",
      telefono_contacto: org.telefono_contacto || "",
      direccion: org.direccion || "",
      politica_privacidad_url: org.politica_privacidad_url || "",
    });
  }, [org]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
      if (logoClaroFile) fd.append("logo_claro", logoClaroFile);
      if (logoOscuroFile) fd.append("logo_oscuro", logoOscuroFile);
      if (faviconFile) fd.append("favicon", faviconFile);

      const updated = await apiRequestFormData<OrganizationData>(
        "/api/core/organizacion/",
        "PATCH",
        fd,
      );
      setBranding(updated);
      setLogoClaroFile(null);
      setLogoOscuroFile(null);
      setFaviconFile(null);
      queryClient.invalidateQueries({ queryKey: ["core", "organizacion"] });
      notifySuccess("Identidad y marca actualizadas correctamente.");
    } catch (err) {
      notifyError(err, "No se pudo guardar la configuración de marca.");
    } finally {
      setSaving(false);
    }
  };

  const handleClearImage = async (field: "limpiar_logo_claro" | "limpiar_logo_oscuro" | "limpiar_favicon") => {
    setSaving(true);
    try {
      const fd = new FormData();
      fd.append(field, "true");
      const updated = await apiRequestFormData<OrganizationData>(
        "/api/core/organizacion/",
        "PATCH",
        fd,
      );
      setBranding(updated);
      queryClient.invalidateQueries({ queryKey: ["core", "organizacion"] });
      notifySuccess("Imagen eliminada.");
    } catch (err) {
      notifyError(err, "No se pudo eliminar la imagen.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <PermissionGuard permission={PERMISOS.core.marca.ver}>
      <Box sx={{ maxWidth: 1020, mx: "auto", display: "flex", flexDirection: "column", gap: 3 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
          <Palette size={24} />
          <Box>
            <Typography variant="h5" sx={{ fontWeight: 800 }}>
              Identidad y Marca de la Organización
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Personaliza el nombre, logos, favicon y colores que aparecen en el inicio de sesión y en toda la plataforma.
            </Typography>
          </Box>
        </Box>

        {isLoading ? (
          <Skeleton variant="rounded" height={420} />
        ) : (
          <Box component="form" onSubmit={handleSave} sx={{ display: "flex", flexDirection: "column", gap: 3 }}>
            <Card variant="outlined">
              <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                  Datos Principales y Colores
                </Typography>
                <Grid container spacing={2}>
                  <Grid size={{ xs: 12, md: 7 }}>
                    <TextField
                      label="Nombre de la organización / empresa"
                      required
                      fullWidth
                      disabled={!canEdit}
                      value={form.nombre}
                      onChange={(e) => setForm({ ...form, nombre: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, md: 5 }}>
                    <TextField
                      label="Nombre corto (barra lateral)"
                      required
                      fullWidth
                      disabled={!canEdit}
                      value={form.nombre_corto}
                      onChange={(e) => setForm({ ...form, nombre_corto: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12 }}>
                    <TextField
                      label="Eslogan / subtítulo en pantalla de acceso"
                      fullWidth
                      disabled={!canEdit}
                      value={form.eslogan}
                      onChange={(e) => setForm({ ...form, eslogan: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
                      <input
                        type="color"
                        disabled={!canEdit}
                        value={form.color_primario}
                        onChange={(e) => setForm({ ...form, color_primario: e.target.value })}
                        style={{ width: 44, height: 40, border: "none", background: "transparent", cursor: "pointer" }}
                      />
                      <TextField
                        label="Color primario"
                        size="small"
                        fullWidth
                        disabled={!canEdit}
                        value={form.color_primario}
                        onChange={(e) => setForm({ ...form, color_primario: e.target.value })}
                      />
                    </Box>
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
                      <input
                        type="color"
                        disabled={!canEdit}
                        value={form.color_secundario}
                        onChange={(e) => setForm({ ...form, color_secundario: e.target.value })}
                        style={{ width: 44, height: 40, border: "none", background: "transparent", cursor: "pointer" }}
                      />
                      <TextField
                        label="Color secundario"
                        size="small"
                        fullWidth
                        disabled={!canEdit}
                        value={form.color_secundario}
                        onChange={(e) => setForm({ ...form, color_secundario: e.target.value })}
                      />
                    </Box>
                  </Grid>
                  <Grid size={{ xs: 12, md: 4 }}>
                    <TextField
                      label="Zona horaria"
                      size="small"
                      fullWidth
                      disabled={!canEdit}
                      value={form.zona_horaria}
                      onChange={(e) => setForm({ ...form, zona_horaria: e.target.value })}
                    />
                  </Grid>
                </Grid>

                <Divider />

                <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                  Logos y Favicon (PNG, JPG, WEBP o ICO · máx. 2 MB)
                </Typography>
                <Grid container spacing={2}>
                  {[
                    {
                      title: "Logo modo claro",
                      url: org?.logo_claro_url,
                      file: logoClaroFile,
                      setFile: setLogoClaroFile,
                      clearKey: "limpiar_logo_claro" as const,
                      bg: "#f8fafc",
                    },
                    {
                      title: "Logo modo oscuro",
                      url: org?.logo_oscuro_url,
                      file: logoOscuroFile,
                      setFile: setLogoOscuroFile,
                      clearKey: "limpiar_logo_oscuro" as const,
                      bg: "#0f172a",
                    },
                    {
                      title: "Favicon",
                      url: org?.favicon_url,
                      file: faviconFile,
                      setFile: setFaviconFile,
                      clearKey: "limpiar_favicon" as const,
                      bg: "#1e293b",
                    },
                  ].map((item) => (
                    <Grid size={{ xs: 12, md: 4 }} key={item.title}>
                      <Box
                        sx={{
                          p: 2,
                          border: 1,
                          borderColor: "divider",
                          borderRadius: 2,
                          display: "flex",
                          flexDirection: "column",
                          gap: 1.5,
                        }}
                      >
                        <Typography variant="body2" sx={{ fontWeight: 700 }}>
                          {item.title}
                        </Typography>
                        <Box
                          sx={{
                            height: 76,
                            bgcolor: item.bg,
                            borderRadius: 1.5,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            p: 1,
                          }}
                        >
                          {item.file ? (
                            <Typography variant="caption" color="primary.main">
                              Nuevo: {item.file.name}
                            </Typography>
                          ) : item.url ? (
                            <Box
                              component="img"
                              src={item.url}
                              alt={item.title}
                              sx={{ maxHeight: 56, maxWidth: "100%", objectFit: "contain" }}
                            />
                          ) : (
                            <Avatar variant="rounded" sx={{ width: 38, height: 38, bgcolor: form.color_primario }}>
                              {(form.nombre_corto || "CR").slice(0, 2).toUpperCase()}
                            </Avatar>
                          )}
                        </Box>
                        {canEdit && (
                          <Box sx={{ display: "flex", gap: 1 }}>
                            <Button
                              component="label"
                              size="small"
                              variant="outlined"
                              startIcon={<Upload size={14} />}
                              fullWidth
                            >
                              Subir
                              <input
                                type="file"
                                hidden
                                accept="image/png,image/jpeg,image/webp,image/x-icon"
                                onChange={(e) => item.setFile(e.target.files?.[0] ?? null)}
                              />
                            </Button>
                            {item.url && (
                              <Button
                                size="small"
                                color="error"
                                variant="outlined"
                                onClick={() => handleClearImage(item.clearKey)}
                                disabled={saving}
                              >
                                <Trash2 size={14} />
                              </Button>
                            )}
                          </Box>
                        )}
                      </Box>
                    </Grid>
                  ))}
                </Grid>

                <Divider />

                <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                  Información de Contacto y Privacidad
                </Typography>
                <Grid container spacing={2}>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      label="Sitio web"
                      fullWidth
                      disabled={!canEdit}
                      value={form.sitio_web}
                      onChange={(e) => setForm({ ...form, sitio_web: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      label="Correo institucional"
                      type="email"
                      fullWidth
                      disabled={!canEdit}
                      value={form.correo_contacto}
                      onChange={(e) => setForm({ ...form, correo_contacto: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      label="Teléfono de contacto"
                      fullWidth
                      disabled={!canEdit}
                      value={form.telefono_contacto}
                      onChange={(e) => setForm({ ...form, telefono_contacto: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      label="URL Política de Privacidad (requerida por Meta)"
                      fullWidth
                      disabled={!canEdit}
                      value={form.politica_privacidad_url}
                      onChange={(e) => setForm({ ...form, politica_privacidad_url: e.target.value })}
                    />
                  </Grid>
                  <Grid size={{ xs: 12 }}>
                    <TextField
                      label="Dirección"
                      fullWidth
                      disabled={!canEdit}
                      value={form.direccion}
                      onChange={(e) => setForm({ ...form, direccion: e.target.value })}
                    />
                  </Grid>
                </Grid>

                {canEdit && (
                  <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
                    <Button
                      type="submit"
                      variant="contained"
                      disabled={saving}
                      startIcon={saving ? <CircularProgress size={16} color="inherit" /> : <Save size={16} />}
                    >
                      Guardar identidad y marca
                    </Button>
                  </Box>
                )}
              </CardContent>
            </Card>
          </Box>
        )}
      </Box>
    </PermissionGuard>
  );
}

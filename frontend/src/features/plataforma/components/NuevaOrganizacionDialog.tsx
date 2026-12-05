"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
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
import { crearOrganizacion, PLATAFORMA_KEYS, type OrganizacionAltaRespuesta } from "../api";
import { notifyError, notifySuccess } from "@/utils/notify";

type Campos = {
  nombre: string;
  slug: string;
  nombre_corto: string;
  dominio: string;
  admin_nombre: string;
  admin_email: string;
  admin_password: string;
};

const VACIO: Campos = {
  nombre: "",
  slug: "",
  nombre_corto: "",
  dominio: "",
  admin_nombre: "",
  admin_email: "",
  admin_password: "",
};

/** Quita los campos opcionales vacíos para que el backend aplique sus valores por defecto. */
function aBody(campos: Campos) {
  return Object.fromEntries(Object.entries(campos).filter(([, v]) => v.trim() !== "")) as Campos;
}

interface NuevaOrganizacionDialogProps {
  open: boolean;
  onCerrar: () => void;
}

export function NuevaOrganizacionDialog({ open, onCerrar }: NuevaOrganizacionDialogProps) {
  const queryClient = useQueryClient();
  const [campos, setCampos] = useState<Campos>(VACIO);
  const [guardando, setGuardando] = useState(false);
  const [creada, setCreada] = useState<OrganizacionAltaRespuesta | null>(null);

  const cambiar = (clave: keyof Campos) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setCampos((prev) => ({ ...prev, [clave]: e.target.value }));

  const cerrar = () => {
    setCampos(VACIO);
    setCreada(null);
    onCerrar();
  };

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    try {
      const respuesta = await crearOrganizacion(aBody(campos));
      setCreada(respuesta);
      queryClient.invalidateQueries({ queryKey: PLATAFORMA_KEYS.organizaciones });
      notifySuccess("Organización creada.");
    } catch (err) {
      notifyError(err, "No se pudo crear la organización.");
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Dialog open={open} onClose={guardando ? undefined : cerrar} maxWidth="sm" fullWidth>
      {creada ? (
        <>
          <DialogTitle>Organización creada</DialogTitle>
          <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
            <Typography variant="body2">
              <strong>{creada.organizacion.nombre}</strong> ya tiene su administrador inicial.
            </Typography>
            <Alert severity="warning">
              Contraseña temporal de <strong>{creada.administrador.email}</strong>:{" "}
              <Box component="code" sx={{ fontWeight: 700 }}>
                {creada.administrador.password_temporal}
              </Box>
              <br />
              Se muestra una sola vez. Cópiala ahora.
            </Alert>
          </DialogContent>
          <DialogActions>
            <Button onClick={cerrar}>Cerrar</Button>
            <Button
              variant="contained"
              component={Link}
              href={`/plataforma/${creada.organizacion.id}`}
              onClick={cerrar}
            >
              Ver organización
            </Button>
          </DialogActions>
        </>
      ) : (
        <Box component="form" onSubmit={enviar}>
          <DialogTitle>Nueva organización</DialogTitle>
          <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>
            <TextField label="Nombre de la organización" required fullWidth value={campos.nombre} onChange={cambiar("nombre")} />
            <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
              <TextField label="Nombre corto" fullWidth value={campos.nombre_corto} onChange={cambiar("nombre_corto")} />
              <TextField
                label="Slug (opcional)"
                helperText="Identificador de respaldo para el login. Si se omite, se genera a partir del nombre."
                fullWidth
                value={campos.slug}
                onChange={cambiar("slug")}
              />
            </Box>
            <TextField
              label="Dominio (opcional)"
              placeholder="ejemplo.cible.app"
              helperText="Sin http:// ni puerto. Sirve para mostrar la marca en el login."
              fullWidth
              value={campos.dominio}
              onChange={cambiar("dominio")}
            />
            <Typography variant="subtitle2" sx={{ fontWeight: 700, mt: 1 }}>
              Administrador inicial
            </Typography>
            <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
              <TextField label="Nombre completo" required fullWidth value={campos.admin_nombre} onChange={cambiar("admin_nombre")} />
              <TextField label="Correo" type="email" required fullWidth value={campos.admin_email} onChange={cambiar("admin_email")} />
            </Box>
            <TextField
              label="Contraseña (opcional)"
              type="password"
              helperText="Si se deja vacía, se genera una temporal que se muestra una sola vez."
              fullWidth
              value={campos.admin_password}
              onChange={cambiar("admin_password")}
              autoComplete="new-password"
            />
          </DialogContent>
          <DialogActions>
            <Button onClick={cerrar} disabled={guardando}>
              Cancelar
            </Button>
            <Button type="submit" variant="contained" disabled={guardando}>
              {guardando ? "Creando..." : "Crear organización"}
            </Button>
          </DialogActions>
        </Box>
      )}
    </Dialog>
  );
}

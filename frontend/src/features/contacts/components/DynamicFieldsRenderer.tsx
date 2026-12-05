"use client";

import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";
import {
  Box,
  Checkbox,
  FormControl,
  FormControlLabel,
  FormHelperText,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  TextField,
  Typography,
} from "@mui/material";
import type { CustomFieldDefinition } from "../types";
import { isValidDisplayDate } from "../dateUtils";

interface DynamicFieldsRendererProps<T extends FieldValues> {
  definitions: CustomFieldDefinition[];
  control: Control<T>;
  namePrefix?: string;
}

export function DynamicFieldsRenderer<T extends FieldValues>({
  definitions,
  control,
  namePrefix = "campos_dinamicos",
}: DynamicFieldsRendererProps<T>) {
  const activeDefs = definitions.filter((d) => d.activo !== false);
  if (activeDefs.length === 0) return null;

  return (
    <Box sx={{ mt: 1 }}>
      <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5 }}>
        Campos Dinámicos
      </Typography>
      <Grid container spacing={2}>
        {activeDefs.map((def) => {
          const fieldPath = `${namePrefix}.${def.clave}` as Path<T>;
          const options = Array.isArray(def.opciones) ? def.opciones.map(String) : [];

          return (
            <Grid size={{ xs: 12, sm: 6 }} key={def.id}>
              <Controller
                name={fieldPath}
                control={control}
                rules={{
                  validate: (val) => {
                    if (def.requerido && (val === undefined || val === null || val === "")) {
                      return `${def.etiqueta} es obligatorio.`;
                    }
                    if (def.tipo === "fecha" && typeof val === "string" && val.trim() !== "") {
                      if (!isValidDisplayDate(val)) {
                        return "Formato inválido. Usa dd/mm/yyyy.";
                      }
                    }
                    return true;
                  },
                }}
                render={({ field, fieldState }) => {
                  if (def.tipo === "booleano") {
                    return (
                      <FormControl error={Boolean(fieldState.error)}>
                        <FormControlLabel
                          control={
                            <Checkbox
                              checked={Boolean(field.value)}
                              onChange={(e) => field.onChange(e.target.checked)}
                            />
                          }
                          label={`${def.etiqueta}${def.requerido ? " *" : ""}`}
                        />
                        {fieldState.error && (
                          <FormHelperText>{fieldState.error.message}</FormHelperText>
                        )}
                      </FormControl>
                    );
                  }

                  if (def.tipo === "seleccion") {
                    return (
                      <FormControl fullWidth size="small" error={Boolean(fieldState.error)}>
                        <InputLabel>{`${def.etiqueta}${def.requerido ? " *" : ""}`}</InputLabel>
                        <Select
                          label={`${def.etiqueta}${def.requerido ? " *" : ""}`}
                          value={field.value ?? ""}
                          onChange={(e) => field.onChange(e.target.value)}
                        >
                          {!def.requerido && (
                            <MenuItem value="">
                              <em>Sin especificar</em>
                            </MenuItem>
                          )}
                          {options.map((opt) => (
                            <MenuItem key={opt} value={opt}>
                              {opt}
                            </MenuItem>
                          ))}
                        </Select>
                        {fieldState.error && (
                          <FormHelperText>{fieldState.error.message}</FormHelperText>
                        )}
                      </FormControl>
                    );
                  }

                  const inputType =
                    def.tipo === "numero"
                      ? "number"
                      : def.tipo === "correo"
                        ? "email"
                        : def.tipo === "url"
                          ? "url"
                          : "text";

                  return (
                    <TextField
                      fullWidth
                      size="small"
                      type={inputType}
                      label={`${def.etiqueta}${def.requerido ? " *" : ""}`}
                      placeholder={def.tipo === "fecha" ? "dd/mm/yyyy" : undefined}
                      value={field.value ?? ""}
                      onChange={(e) => field.onChange(e.target.value)}
                      error={Boolean(fieldState.error)}
                      helperText={
                        fieldState.error?.message ||
                        (def.tipo === "fecha" ? "Formato dd/mm/yyyy" : undefined)
                      }
                    />
                  );
                }}
              />
            </Grid>
          );
        })}
      </Grid>
    </Box>
  );
}

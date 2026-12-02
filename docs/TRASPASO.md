# Traspaso al profesor (admin, dueño final)

Alex crea las cuentas y luego las traspasa al profesor. La contraseña
compartida NO es el método permanente: es solo el puente hasta que el
profesor sea dueño con su propia 2FA.

## 1. Cuentas a traspasar

| Cuenta | Dueño final | Cómo se traspasa |
|---|---|---|
| Correo del proyecto | Profesor | Cambiar correo/teléfono de recuperación al del profesor |
| Brevo | Profesor | Invitar al profesor como administrador; Alex sale como colaborador o se elimina su acceso |
| GitHub (repo) | Profesor | Transferir el repo o invitarlo como owner/admin de la organización |
| Dominio (si lo hay) | Profesor | Transferir el dominio a su cuenta |

## 2. Pasos de traspaso (en orden)

1. El profesor activa **2FA** en correo, Brevo y GitHub con su propio
   dispositivo. Nada de compartir códigos por chat.
2. Cambiar **correo y teléfono de recuperación** de la cuenta del proyecto
   a los del profesor.
3. **Rotar todas las contraseñas** creadas por Alex: correo, Brevo,
   usuarios del panel (`admin`/`colaborador` en el panel, no en `.env`
   después del primer arranque).
4. Rotar la **BREVO_API_KEY** (generar una nueva en Brevo, borrar la vieja)
   y actualizar `.env` en la computadora del admin.
5. Cambiar `UNSUBSCRIBE_SECRET` en `.env`.
6. Verificar que Alex ya **no** tiene acceso como dueño: solo como
   colaborador invitado, o sin acceso, según acuerden.

## 3. Backups de la BD

- La BD local es `data/boletin.db` (SQLite). **No está en git.**
- Respaldo: copiar `data/boletin.db` a un lugar seguro cada semana
  (o antes de cada envío). Para restaurar, basta copiar el archivo de vuelta.
- Al escalar a Postgres, el respaldo pasa a `pg_dump` diario.

## 4. Qué NO está en git (y no debe estar)

- `.env` (claves, contraseñas semilla, secretos)
- `*.db` (base de datos con destinatarios)
- Claves de Brevo, tokens de GitHub
- `data/email_preview.html` generado, logs

## 5. Checklist de entrega al admin

- [ ] Repo clonado / `git pull` funciona en su computadora
- [ ] `pip install -r requirements.txt` sin errores
- [ ] `.env` creado desde `.env.example` con sus valores
- [ ] `python scripts/seed.py` + `python scripts/verify.py` en OK
- [ ] `streamlit run app.py` abre y el login admin funciona
- [ ] Contraseñas semilla cambiadas
- [ ] Brevo con remitente verificado y envío de prueba a lista pequeña OK
- [ ] Copia de respaldo de `data/boletin.db` guardada
- [ ] 2FA del profesor activa en correo, Brevo y GitHub

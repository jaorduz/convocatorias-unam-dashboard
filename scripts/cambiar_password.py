"""Cambiar la contraseña de un usuario del panel (admin o colaborador).

Uso:
    python scripts/cambiar_password.py admin
    python scripts/cambiar_password.py colaborador

La contraseña nueva se pide con getpass: no se escribe en pantalla
ni queda en el historial del shell. NUNCA la pases como argumento
ni la escribas en el chat.

Por qué hace falta este script: las contraseñas semilla viven en
.env (ADMIN_PASSWORD / COLAB_PASSWORD) pero seed.py solo crea el
usuario si NO existe. Cambiar .env NO cambia la contraseña de un
usuario ya creado; hay que actualizar el hash en la base de datos,
que es lo que hace este script. Después actualiza también el valor
en .env con la misma contraseña nueva: si la base se borra y se
vuelve a sembrar, el usuario se recrea con esa contraseña.
Mínimo 8 caracteres.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.auth import check_password, hash_password
from src.db import session as new_session
from src.models import Usuario


def cambiar(db, username, nueva):
    """Actualiza el hash de `username` con `nueva`. Devuelve True si
    el usuario existe y la contraseña quedó verificada."""
    usuario = db.query(Usuario).filter_by(username=username).first()
    if usuario is None:
        return False
    usuario.password_hash = hash_password(nueva)
    db.commit()
    return check_password(nueva, usuario.password_hash)


def main():
    parser = argparse.ArgumentParser(
        description="Cambiar la contraseña de un usuario del panel.")
    parser.add_argument("usuario", help="username exacto (admin o colaborador)")
    parser.add_argument("--db", default=None,
                        help="URL de BD (por defecto, config.DATABASE_URL)")
    args = parser.parse_args()
    if args.db is None:
        db = new_session()
    else:
        from src.models import get_session
        db = get_session(args.db)
    usuario = db.query(Usuario).filter_by(username=args.usuario).first()
    if usuario is None:
        existentes = [u.username for u in db.query(Usuario).all()]
        print(f"Usuario '{args.usuario}' no existe. Usuarios: {existentes}")
        sys.exit(1)
    nueva = getpass.getpass("Contraseña nueva: ")
    confirmar = getpass.getpass("Repite la contraseña nueva: ")
    if nueva != confirmar:
        print("No coinciden. No se cambió nada.")
        sys.exit(1)
    if len(nueva) < 8:
        print("Mínimo 8 caracteres. No se cambió nada.")
        sys.exit(1)
    if cambiar(db, args.usuario, nueva):
        print(f"Contraseña de '{args.usuario}' actualizada y verificada.")
        print("Actualiza también el mismo valor en .env (ADMIN_PASSWORD "
              "o COLAB_PASSWORD) para que un futuro re-seed use la nueva.")
    else:
        print("No se pudo actualizar la contraseña.")
        sys.exit(1)
    db.close()


if __name__ == "__main__":
    main()

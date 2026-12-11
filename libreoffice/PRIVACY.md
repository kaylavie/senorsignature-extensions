# Privacy Policy

Señor Signature for LibreOffice Writer

Last updated: December 8, 2026

## Local processing

Señor Signature is designed to create, process and store
signatures locally on the user's device.

No Señor Signature account is required.

## Information stored

The extension may store:

- Signature images.
- Signature names.
- Handwritten stroke coordinates.
- Typed names and initials.
- Signature refinement settings.
- Local library metadata.

## Storage location

By default, signature files are stored under:

~/.local/share/senorsignature/signatures/

The extension respects XDG_DATA_HOME where configured.

## Data protection

The Linux implementation uses restricted filesystem
permissions for signature storage.

Signature files are not encrypted by the extension.
Users are responsible for securing their devices and backups.

## Portable files

Exported .ssig and .sslib files may contain sensitive
signature information and are not encrypted.

Users should only share these files with trusted recipients.

## Document insertion

Inserted signatures become part of the document.
Deleting a signature from the local library does not
remove copies embedded in existing documents.

## Data deletion

Users can delete saved signatures through the library.

Exported backups and signatures embedded in documents
must be removed separately.

## External services

The extension is designed to operate without a centralized
signature storage service.

This policy applies to the LibreOffice extension,
not the separate Señor Signature website.

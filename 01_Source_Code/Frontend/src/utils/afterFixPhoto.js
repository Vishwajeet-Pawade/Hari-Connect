export const MAX_AFTER_FIX_PHOTO_BYTES = 6 * 1024 * 1024; // 6 MB

export function readAfterFixPhoto(file) {
  return new Promise((resolve, reject) => {
    if (!file) {
      reject(new Error('No image selected.'));
      return;
    }
    if (!file.type || !file.type.startsWith('image/')) {
      reject(new Error('Only image files are allowed (JPEG, PNG, WebP, etc.).'));
      return;
    }
    if (file.size > MAX_AFTER_FIX_PHOTO_BYTES) {
      reject(new Error('Image must be 6 MB or smaller.'));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string' && reader.result.startsWith('data:image/')) {
        resolve(reader.result);
      } else {
        reject(new Error('Selected file could not be read as an image.'));
      }
    };
    reader.onerror = () => reject(new Error('Failed to read image file.'));
    reader.readAsDataURL(file);
  });
}

import { ApiError } from "../api";

export function errorList(e: unknown): string[] {
  if (e instanceof ApiError) return e.errors;
  if (e instanceof Error) return [e.message];
  return [String(e)];
}

export default function Errors({ errors, title = "Có lỗi cần sửa" }: { errors: string[]; title?: string }) {
  if (!errors.length) return null;
  return (
    <div className="alert err" role="alert">
      <b>{title}</b>
      <ul>
        {errors.slice(0, 12).map((e, i) => (
          <li key={i}>{e}</li>
        ))}
        {errors.length > 12 && <li>… và {errors.length - 12} lỗi khác</li>}
      </ul>
    </div>
  );
}

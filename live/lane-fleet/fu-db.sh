Q() { psql -h 127.0.0.1 -d sample_project_l9fu -Atc "$1"; }
echo "== folders (path | deleted)"; Q "select materialized_path || ' | ' || coalesce(name,'') || ' | del=' || is_deleted from folders order by materialized_path"
echo "== files (folder path / name | size | deleted)"; Q "select coalesce(fo.materialized_path,'<root>') || ' / ' || f.name || ' | ' || f.size_bytes || ' | del=' || f.is_deleted from files f left join folders fo on fo.folder_id=f.folder_id order by 1"
echo "== upload_sessions (file | status | chunks done/total | bytes received/total | expires)"; Q "select file_name || ' | ' || status || ' | ' || chunks_completed || '/' || total_chunks || ' | ' || bytes_received || '/' || total_size || ' | ' || to_char(expires_at,'HH24:MI') from upload_sessions order by created_at"
echo "== upload_chunks by session status"; Q "select s.file_name || ' | chunks=' || count(c.*) || ' | ' || coalesce(string_agg(distinct c.status, ','),'') from upload_sessions s left join upload_chunks c on c.session_id=s.session_id group by s.file_name, s.session_id order by 1"
echo "== storage dir"; du -sh ~/l9-fu-run/files; find ~/l9-fu-run/files -type f | wc -l

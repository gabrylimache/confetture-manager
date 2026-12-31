-- Riparte da zero tenendo il login admin (tabella `users`).
-- Da eseguire in phpMyAdmin DOPO aver esportato una copia del database.
-- Cancella Confetture (con brani, voti, scalette e notifiche), utenti
-- dell'area pubblica e registro degli accessi admin.
DELETE FROM confetture;
DELETE FROM site_users;
DELETE FROM admin_access_logs;

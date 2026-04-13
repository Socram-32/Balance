INSERT INTO leyes (clave, nombre, abreviatura, ambito, autoridad_emisora, fecha_publicacion, fecha_ultima_reforma, fuente_url)
VALUES
('CCF', 'Código Civil Federal', 'CCF', 'federal', 'Cámara de Diputados del H. Congreso de la Unión', '1928-05-26', '2024-05-20', 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CCF.pdf'),
('CNPCF', 'Código Nacional de Procedimientos Civiles y Familiares', 'CNPCF', 'federal', 'Congreso de la Unión', '2023-06-07', '2023-06-07', 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CNPCF.pdf');

INSERT INTO articulos (ley_id, numero, rubro, texto_vigente, vigente_desde)
SELECT id, '1', 'De las personas', 'Las personas nacen libres e iguales en dignidad y derechos.', '2024-05-21'
FROM leyes WHERE clave = 'CCF';

INSERT INTO articulos (ley_id, numero, rubro, texto_vigente, vigente_desde)
SELECT id, '2', 'Aplicación supletoria', 'Las disposiciones de este Código se interpretarán conforme a la Constitución y a los derechos humanos.', '2024-05-21'
FROM leyes WHERE clave = 'CCF';

INSERT INTO reformas (ley_id, articulo_id, fecha_publicacion, descripcion, dof_url, tipo)
SELECT l.id, a.id, '2024-05-20', 'Se adiciona párrafo sobre igualdad sustantiva y perspectiva de género.', 'https://www.dof.gob.mx/', 'adicion'
FROM leyes l
JOIN articulos a ON a.ley_id = l.id AND a.numero = '1'
WHERE l.clave = 'CCF';

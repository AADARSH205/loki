declare module 'better-sqlite3' {
  namespace Database {
    type Database = any;
  }
  interface Database {
    pragma(source: string): any;
    exec(source: string): this;
    prepare(source: string): any;
    close(): this;
  }
  const Database: {
    new (filename: string, options?: any): Database;
  };
  export = Database;
}

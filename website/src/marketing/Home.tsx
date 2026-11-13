import Capabilities from "./Capabilities";
import Hero from "./Hero";
import { Adopt, Checking, ConsoleShowcase, Guard, Problem, Proof, Providers } from "./HomeSections";
import Story from "./Story";

export default function Home() {
  return (
    <>
      <Hero />
      <Providers />
      <Problem />
      <Story />
      <Capabilities />
      <Checking />
      <Proof />
      <Guard />
      <ConsoleShowcase />
      <Adopt />
    </>
  );
}
